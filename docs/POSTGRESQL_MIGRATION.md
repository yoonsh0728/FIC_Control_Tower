# PostgreSQL 전환 가이드 (Phase 6)

현재 저장소는 SQLite 이며, 모든 SQL 은 `database/db.py` 한 곳에만 있습니다. 화면(pages)·계산(services)은 DB 종류를 모릅니다.

## 1. 데이터 내보내기
```bash
python -m database.export_data export/      # 외래키 순서대로 테이블별 CSV
```

## 2. 스키마 변환 (`database/schema.sql` 기준)
| SQLite | PostgreSQL |
|---|---|
| `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY` |
| `REAL` | `NUMERIC(18,2)` (금액), `DOUBLE PRECISION` (비율) |
| `TEXT` 날짜 (`YYYY-MM-DD`) | `DATE` |
| `CURRENT_TIMESTAMP` 문자열 | `TIMESTAMPTZ DEFAULT now()` |
| `is_demo INTEGER` | `BOOLEAN` |
| CHECK / FOREIGN KEY / UNIQUE | 그대로 사용 |

## 3. `database/db.py` 수정 지점
- 연결: `sqlite3.connect` → `psycopg.connect(config.DB_URL)` (환경변수로 주입, 코드에 비밀번호 금지)
- 플레이스홀더: `?` → `%s`
- `INSERT OR IGNORE` (lookup 시드) → `INSERT ... ON CONFLICT DO NOTHING`
- `ON CONFLICT(...) DO UPDATE` 구문은 PostgreSQL 과 호환
- `cursor.lastrowid` → `INSERT ... RETURNING id`
- `executescript` → 변환된 스키마 파일을 마이그레이션 도구(Alembic 등)로 관리
- `PRAGMA foreign_keys` 제거 (PostgreSQL 은 항상 적용)
- `sqlite_master` 조회(export) → `information_schema.tables`

## 4. 검증
`pytest` 는 임시 DB 경로를 사용합니다. PostgreSQL 전환 시 테스트용 DB URL 을 fixture 로 바꾸고 동일한 테스트(현재 100여 개)를 통과시키면 화면·계산 결과가 동일함을 확인할 수 있습니다.
