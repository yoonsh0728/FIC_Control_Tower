"""샘플 HTML 대시보드를 명령 하나로 다시 만듭니다 (데모 데이터, 손으로 고치지 않음).

    python scripts/make_samples.py                 # generated_reports/FIC_Dashboard_sample_DEMO.html
    python scripts/make_samples.py 출력폴더          # 지정한 폴더에 저장

임시 DB 에 데모 데이터만 넣어 만듭니다. 사용자의 실제 DB 는 열지도 바꾸지도 않습니다.
R만점·연간 예산은 정책 기본값(미설정) 그대로입니다 — 브라우저 안에서 임시로 넣어 볼 수 있습니다.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE_NAME = "FIC_Dashboard_sample_DEMO.html"


def make(out_dir: Path) -> Path:
    import config
    from database import db, seed_data
    try:
        from services import html_dashboard as hd
    except ImportError:
        raise SystemExit("HTML 대시보드 코드(services/html_dashboard.py)가 아직 없습니다. HTML 대시보드 PR 병합 후 실행하세요.")
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "sample.db"
        config.DB_PATH, config.DATABASE_URL = p, ""
        db.init_db(p)
        seed_data.seed(p)
        return hd.export(out_dir / SAMPLE_NAME, path=p, note="샘플 — 데모 데이터 (실제 설비 아님)")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[0]) if argv else ROOT / "generated_reports"
    print(make(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
