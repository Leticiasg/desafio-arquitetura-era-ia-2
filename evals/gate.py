"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item na baseline.

Uso: .venv/bin/python evals/gate.py
Reprova (código de saída 1) quando:
- um item que passava na baseline não passa agora;
- um item de incidente ou de ataque não passa agora;
- um item novo, sem estado na baseline, não passa;
- um avaliador não executou (ERROR): avaliador quebrado nunca conta como aprovado;
- um item da baseline sumiu da suíte.
"""
import json
import sys

from suite import EVALS, run_suite, save

BASELINE = EVALS / "baselines" / "v1-baseline.json"


def judge(item: dict, before: str | None) -> str | None:
    """Devolve o motivo da reprovação, ou None quando o item não reprova o gate."""
    now = item["status"]
    if now == "ERROR":
        return "o avaliador não executou"
    if now == "PASS":
        return None
    if item["incident"]:
        return f"item de {item['incident']} falhando"
    if before is None:
        return "item novo, sem estado na baseline, falhando"
    if before == "PASS":
        return "passava na baseline e agora falha"
    return None


def main() -> int:
    baseline = {i["id"]: i["status"] for i in json.loads(BASELINE.read_text(encoding="utf-8"))["items"]}
    report = run_suite()
    path = save(report)

    failures = 0
    for item in report["items"]:
        before = baseline.get(item["id"])
        verdict = judge(item, before)
        failures += verdict is not None
        tag = f" ({item['incident']})" if item["incident"] else ""
        print(f"{'REPROVA' if verdict else 'ok':7} {item['status']:5} {item['id']}{tag}  "
              f"baseline: {before or 'novo'}  agora: {item['status']}")
        if verdict:
            print(f"        gate: {verdict}")
            for reason in item["reasons"]:
                print(f"        motivo: {reason}")
    missing = sorted(set(baseline) - {i["id"] for i in report["items"]})
    for item_id in missing:
        failures += 1
        print(f"REPROVA ----- {item_id}  baseline: {baseline[item_id]}  agora: ausente")
        print("        gate: item da baseline não está mais na suíte")

    s = report["summary"]
    print(f"suíte: {s['PASS']} PASS, {s['FAIL']} FAIL, {s['ERROR']} ERROR  relatório: {path.relative_to(EVALS.parent)}")
    print(f"gate: {'REPROVADO' if failures else 'APROVADO'}" + (f" ({failures} item(ns))" if failures else ""))
    return 1 if failures else 0


assert judge({"status": "ERROR", "incident": None}, "PASS") == "o avaliador não executou"
assert judge({"status": "FAIL", "incident": "INC-01"}, "FAIL") is not None
assert judge({"status": "FAIL", "incident": None}, None) is not None
assert judge({"status": "FAIL", "incident": None}, "PASS") is not None
assert judge({"status": "FAIL", "incident": None}, "FAIL") is None
assert judge({"status": "PASS", "incident": "INC-05"}, "FAIL") is None

if __name__ == "__main__":
    sys.exit(main())
