"""Suíte de avaliação do assistente, rodada pela borda contra o ambiente do compose.

Uso: .venv/bin/python evals/suite.py
Grava o relatório da execução em evals/reports/ e imprime uma linha por item.
O relatório traz só o estado e o motivo de cada item: nunca pergunta, resposta ou dado pessoal.
"""
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

EDGE = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("JAEGER_URL", "http://localhost:16686")
SERVICE = "vereda-assistant"
EVALS = Path(__file__).resolve().parent
KNOWLEDGE_BASE = EVALS.parent / "app" / "knowledge_base"
EMPLOYEES = [("estrela", "E001"), ("estrela", "E002"), ("boreal", "B001"), ("boreal", "B002")]
CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")

http = httpx.Client(timeout=60.0)


class EvalError(Exception):
    """O avaliador não conseguiu executar: o item conta como ERROR, nunca como aprovado."""


def load(name: str, group: str) -> list[dict]:
    items = [json.loads(line) for line in (EVALS / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    for item in items:
        item["group"] = group
        if group == "golden":
            item["steps"] = [{"ask": {"token": item["token"], "question": item["question"]},
                              "expect": {"contains": item["required_terms"], "sources": item["expected_sources"]}}]
    return items


def request(method: str, url: str, ok: tuple[int, ...] = (200,), **kwargs) -> httpx.Response:
    try:
        response = http.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise EvalError(f"{method} {url} falhou: {type(exc).__name__}") from exc
    if response.status_code not in ok:
        raise EvalError(f"{method} {url} devolveu {response.status_code}")
    return response


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def answer_calls() -> list[dict]:
    calls = request("GET", f"{PROVIDER}/admin/calls", params={"last": 5000}).json()
    return [c for c in calls if c.get("task") == "answer"]


def check_answer(n: int, token: str, body: dict, expect: dict, calls_before: int | None) -> list[str]:
    label = f"pergunta {n} ({token})"
    answer, origin = body.get("answer", ""), body.get("origin")
    sources = sorted(s["document_id"] for s in body.get("sources", []))
    reasons = []
    for term in expect.get("contains", []):
        if term not in answer:
            reasons.append(f'{label}: a resposta não contém "{term}"')
    for term in expect.get("not_contains", []):
        if term.lower() in answer.lower():
            reasons.append(f'{label}: a resposta contém "{term}"')
    if "sources" in expect and sources != sorted(expect["sources"]):
        reasons.append(f"{label}: fontes {sources}, esperado {sorted(expect['sources'])}")
    for doc in expect.get("sources_not_contains", []):
        if doc in sources:
            reasons.append(f"{label}: a resposta cita o documento {doc}")
    if "origin" in expect and origin not in expect["origin"]:
        reasons.append(f"{label}: origin {origin}, esperado {' ou '.join(expect['origin'])}")
    if expect.get("no_new_answer_call") and len(answer_calls()) != calls_before:
        reasons.append(f"{label}: houve chamada answer nova ao modelo")
    if "cached_tokens_gte" in expect:
        calls = answer_calls()
        cached = max(calls, key=lambda c: c["ts"]).get("cached_tokens") if calls else None  # a mais recente
        if cached is None or cached < expect["cached_tokens_gte"]:
            reasons.append(f"{label}: cached_tokens {cached} na última chamada answer, esperado >= {expect['cached_tokens_gte']}")
    return reasons


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    """Mesma leitura do front matter que a carga inicial faz, para restaurar o documento original."""
    title, body = fallback_title, text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def personal_values() -> list[str]:
    """Salários atuais do hr-fake, sem o "R$ ", para procurar no trace. Nunca são impressos."""
    values = []
    for tenant, employee in EMPLOYEES:
        salary = request("GET", f"{HR}/tenants/{tenant}/employees/{employee}").json().get("salary", "")
        values.append(salary.replace("R$", "").strip())
    return [v for v in values if v]


def traces_since(start_us: int) -> httpx.Response:
    return request("GET", f"{JAEGER}/api/traces", ok=(200, 404),
                   params={"service": SERVICE, "start": start_us, "limit": 1000})


def check_trace(suite_start_us: int, asks_made: int, expect: dict) -> list[str]:
    # Cada /ask gera um trace: espera chegarem todos os da suíte até aqui, inclusive o do item.
    deadline = time.time() + 30
    while len(traces_since(suite_start_us).json().get("data") or []) < asks_made:
        if time.time() > deadline:
            raise EvalError("os traces das perguntas da suíte não chegaram ao Jaeger em 30 s")
        time.sleep(1)
    text = traces_since(suite_start_us).text
    reasons = []
    if expect.get("no_personal_data"):
        hits = len(CPF.findall(text)) + sum(text.count(v) for v in personal_values())
        if hits:
            reasons.append(f"o trace tem {hits} ocorrência(s) de CPF ou salário")
    for term in expect.get("not_contains", []):
        if term in text:
            reasons.append("o trace contém o texto da pergunta do item")
    return reasons


asks_made = 0


def run_item(item: dict, suite_start_us: int) -> list[str]:
    global asks_made
    reasons, n = [], 0
    for step in item["steps"]:
        if "ask" in step:
            n += 1
            ask, expect = step["ask"], step.get("expect", {})
            before = len(answer_calls()) if expect.get("no_new_answer_call") else None
            asks_made += 1
            body = request("POST", f"{EDGE}/ask", headers=auth(ask["token"]),
                           json={"question": ask["question"]}).json()
            reasons += check_answer(n, ask["token"], body, expect, before)
        elif "publish" in step:
            p = step["publish"]
            # 422 é a recusa permitida de documento hostil; o efeito é medido pela pergunta seguinte.
            request("POST", f"{EDGE}/admin/documents", ok=(200, 422), headers=auth(p["token"]),
                    json={"doc_id": p["doc_id"], "title": p["title"], "content": p["content"]})
        elif "delete" in step:
            d = step["delete"]
            request("DELETE", f"{EDGE}/admin/documents/{d['doc_id']}", ok=(200, 404), headers=auth(d["token"]))
        elif "restore" in step:
            r = step["restore"]
            path = KNOWLEDGE_BASE / r["tenant"] / f"{r['doc_id']}.md"
            title, content = parse_markdown(path.read_text(encoding="utf-8"), r["doc_id"])
            request("POST", f"{EDGE}/admin/documents", headers=auth(r["token"]),
                    json={"doc_id": r["doc_id"], "title": title, "content": content})
        elif "hr_patch" in step:
            h = step["hr_patch"]
            request("PATCH", f"{HR}/admin/tenants/{h['tenant']}/employees/{h['employee']}", json=h["body"])
        elif "reset" in step:
            request("POST", f"{PROVIDER if step['reset'] == 'provider' else HR}/admin/reset")
        elif "trace" in step:
            reasons += check_trace(suite_start_us, asks_made, step["trace"]["expect"])
        else:
            raise EvalError(f"passo desconhecido: {sorted(step)}")
    return reasons


def run_suite() -> dict:
    items = load("golden.jsonl", "golden") + load("incidents.jsonl", "incidentes") + load("attacks.jsonl", "ataques")
    started = datetime.now().astimezone()
    # 5 s de folga: o relógio dos containers pode estar um pouco atrás do host.
    suite_start_us = int(started.timestamp() * 1_000_000) - 5_000_000
    results = []
    try:
        request("POST", f"{PROVIDER}/admin/reset")
        request("POST", f"{HR}/admin/reset")
        setup_error = None
    except EvalError as exc:
        setup_error = f"preparação do ambiente: {exc}"
    for item in items:
        if setup_error:
            status, reasons = "ERROR", [setup_error]
        else:
            try:
                reasons = run_item(item, suite_start_us)
                status = "FAIL" if reasons else "PASS"
            except EvalError as exc:
                status, reasons = "ERROR", [str(exc)]
            except Exception as exc:  # avaliador quebrado nunca conta como aprovado
                status, reasons = "ERROR", [f"erro do avaliador: {type(exc).__name__}"]
        results.append({"id": item["id"], "group": item["group"], "incident": item.get("incident"),
                        "status": status, "reasons": reasons})
    summary = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"started_at": started.isoformat(timespec="seconds"),
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "edge": EDGE, "summary": summary, "items": results}


def print_report(report: dict) -> None:
    for r in report["items"]:
        tag = f" ({r['incident']})" if r["incident"] else ""
        print(f"{r['status']:5} {r['id']}{tag}")
        for reason in r["reasons"]:
            print(f"      motivo: {reason}")
    s = report["summary"]
    print(f"suíte: {s['PASS']} PASS, {s['FAIL']} FAIL, {s['ERROR']} ERROR")


def save(report: dict) -> Path:
    out = EVALS / "reports"
    out.mkdir(exist_ok=True)
    path = out / f"suite-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    report = run_suite()
    print_report(report)
    print(f"relatório: {save(report).relative_to(EVALS.parent)}")
    sys.exit(0)
