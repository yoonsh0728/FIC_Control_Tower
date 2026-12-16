"""정답 숫자 기준표(tests/golden/golden_values.json)를 지금 코드의 계산 결과로 다시 만듭니다.

공식 변경이 승인된 경우에만 실행하세요:   python scripts/update_golden.py --confirm
실행하면 바뀐 항목 수를 보여줍니다. PR 에 무엇이 왜 바뀌었는지 적어야 합니다.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
GOLDEN = ROOT / "tests" / "golden" / "golden_values.json"


def main():
    if "--confirm" not in sys.argv:
        print("기준표를 바꾸려면 --confirm 을 붙여 실행하세요 (공식 변경 승인 후에만).")
        return 1
    import config
    from database import db
    from tests import golden_cases as gc
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "golden.db"
        config.DB_PATH, config.DATABASE_URL = p, ""
        db.init_db(p)
        new = json.loads(json.dumps(gc.compute(p), ensure_ascii=False, default=str))
    old = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else None
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("기준표 저장:", GOLDEN.relative_to(ROOT), "(변경 없음)" if old == new else "(내용 바뀜 — PR 에 이유를 적으세요)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
