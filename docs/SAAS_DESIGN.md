# FIC Control Tower — SaaS 전환 설계서

작성일 2026-12-09 · 상태: **설계·검토 단계** (코드·DB 변경, 배포 없음)
기준: 현재 코드 (28개 테이블, 6개 메뉴, Streamlit + SQLite/PostgreSQL)

---

## 0. 요약

| 항목 | 설계 결정 |
|---|---|
| 데이터 공간 | **회사(Organization) 1개 = 독립 데이터 공간.** 모든 업무 데이터 행에 `org_id` |
| 격리 방식 | 하나의 PostgreSQL DB 공유 + **행 단위 보안(RLS)** + 앱 필터의 **이중 차단** |
| 현장 구조 | 회사 → **현장(Site, 기존 `sites`)** → **투자사업(Project, 기존 `projects`)** — 기존 계층을 그대로 사용 |
| 권한 | 회사 역할 **Admin / Editor / Viewer** + (선택) 현장별 접근 제한 |
| 인증 | **Google 로그인** (Streamlit `st.login`, OIDC). 비밀번호 저장 없음 |
| 동시 수정 | 행마다 `version` 번호 → 다른 사람이 먼저 저장하면 경고 후 저장 거부 (낙관적 잠금) |
| 변경 이력 | `audit_log` 테이블에 누가·언제·무엇을(변경 전/후 값) 기록 |
| AI 사용량 | 호출마다 토큰·비용 기록, 회사별 월 한도 (요금제와 연동) |
| 유료화 | `plans` / `subscriptions` 테이블로 요금제·한도 관리, 결제 연동은 후속 단계 |
| 기존 기능 | 6개 메뉴·`services/` 계산 로직 **변경 없음.** 바뀌는 것은 DB 접근 계층(조회 범위)과 화면 권한 |
| 산업 중립 | 산업·시설유형·설비유형·원가분류는 **공통 기본값 + 회사별 추가** 방식 (특정 산업 하드코딩 없음) |

---

## 1. 현재 구조 분석 (설계 출발점)

```
industries   facility_types   cost_categories   equipment_types      ← 기준코드 (전역, name UNIQUE)
     └────────┬───────┘
            sites  (사업장/현장, name UNIQUE)
     ┌────────┼──────────────────────────────┐
  projects   energy_costs / energy_usage     equipment_systems
     │       utility_reviews → utility_loads      │ om_costs, lcc_studies → lcc_alternatives
     ├ capex_items  investment_alternatives  risks  monthly_expenditures
     ├ design_reviews → design_options   contracts → change_orders
     ├ milestones  monthly_plans  decisions        replacement_plans
fx_rates (환율, 전역)    app_settings (앱 설정, 전역)
```

SaaS 관점의 문제점:
1. 회사 구분이 없음 → 모든 데이터가 하나의 공간
2. `sites.name`, 기준코드 `name` 이 **전역 UNIQUE** → A사와 B사가 같은 현장명 "본사"를 쓸 수 없음
3. `app_settings` 가 전역 → 회사별 설정 불가
4. 사용자·권한·이력 테이블 없음
5. 연결이 세션(스레드)당 1개 → 사용자 수가 늘면 연결 풀 필요

좋은 점: 계산 로직이 `services/` 에 분리되어 있고, 화면은 `database/db.py` 의 공통 함수로 DB 에 접근 → **DB 접근 계층 한 곳을 고치면 6개 메뉴 전체에 회사 범위를 적용**할 수 있음.

---

## 2. 데이터 격리 방식 비교와 선택

| 방식 | 설명 | 격리 강도 | 운영 비용 | 신규 회사 추가 | 판단 |
|---|---|---|---|---|---|
| A. 회사별 DB | 회사마다 별도 PostgreSQL DB | 최고 | 회사 수만큼 증가 | DB 생성 필요 | 대기업 전용 옵션으로 보류 |
| B. 회사별 스키마 | 한 DB 안에 회사마다 schema | 높음 | 중간, 스키마 수백 개 시 마이그레이션 부담 | 스키마 생성 | 비권장 |
| **C. 공유 테이블 + org_id + RLS** | 모든 행에 `org_id`, DB 가 다른 회사 행을 숨김 | 높음 (DB 수준 강제) | 최저 | **행 1개 추가** | **채택** |

**채택 이유:** 새 회사 가입 = `organizations` 에 행 1개 추가 → 기존 회사 데이터·구조에 영향 0. 스키마 변경은 한 번으로 모든 회사에 적용. 대기업이 물리 분리를 요구하면 같은 코드로 **전용 DB(A안)** 를 따로 띄우는 "Enterprise 전용 인스턴스" 로 대응.

### 이중 차단 구조
```
요청 ─▶ ① 앱 계층: 로그인 사용자 → 현재 회사 org_id 확정, 모든 조회에 org_id 조건
        ② DB 계층 (RLS): 트랜잭션 시작 시 SET LOCAL app.org_id = '<id>'
                         정책: org_id = current_setting('app.org_id')  → 조건을 빠뜨린 쿼리도 다른 회사 행은 0건
        ③ 앱 전용 DB 계정: 테이블 소유자 아님 (RLS 우회 불가), 관리자 작업은 별도 계정
```
- 앱 코드에 실수가 있어도 ②가 막고, DB 정책에 실수가 있어도 ①이 막음
- 회사 간 격리 자동 테스트를 CI 에 포함 (A사 사용자로 B사 ID 를 직접 요청 → 0건/거부 확인, 전 테이블 대상)

---

## 3. 데이터베이스 구조

### 3.1 신규 테이블 (플랫폼)

```sql
-- 회사
organizations (
  id            UUID PK,
  name          TEXT NOT NULL,
  slug          TEXT UNIQUE NOT NULL,        -- URL·표시용
  status        TEXT NOT NULL DEFAULT 'active',  -- active | suspended | deleted
  plan_id       → plans,
  base_currency TEXT DEFAULT 'KRW',
  created_at, updated_at
)

-- 사용자 (Google 계정)
users (
  id             UUID PK,
  email          TEXT UNIQUE NOT NULL,       -- 소문자 정규화
  google_sub     TEXT UNIQUE,                -- Google 고유 ID (이메일 변경 대비)
  name, picture_url,
  is_platform_admin BOOLEAN DEFAULT false,   -- 운영사 관리자
  last_login_at, created_at
)

-- 회사 소속·역할 (한 사용자가 여러 회사에 소속 가능)
memberships (
  id, org_id → organizations, user_id → users,
  role        TEXT NOT NULL,                 -- admin | editor | viewer
  site_scope  TEXT NOT NULL DEFAULT 'all',   -- all | selected
  status      TEXT DEFAULT 'active',         -- active | disabled
  created_at, UNIQUE (org_id, user_id)
)

-- 현장별 접근 제한 (site_scope = 'selected' 일 때만)
membership_sites ( membership_id → memberships, site_id → sites, PRIMARY KEY (membership_id, site_id) )

-- 초대
invitations (
  id, org_id, email, role, site_ids JSONB NULL,
  token_hash  TEXT UNIQUE,                   -- 원문 토큰은 저장하지 않음
  invited_by → users, expires_at (기본 7일),
  accepted_at, revoked_at, created_at
)

-- 변경 이력
audit_log (
  id BIGINT PK, org_id, user_id,
  table_name, row_id, action,                -- insert | update | delete | restore
  before JSONB, after JSONB,                 -- 변경된 컬럼만
  created_at, ip_hash
)

-- AI 사용량
ai_usage (
  id BIGINT PK, org_id, user_id,
  feature TEXT,                              -- 어느 메뉴/기능에서 호출했는지
  model TEXT, input_tokens INT, output_tokens INT,
  cost_usd NUMERIC(10,6), status TEXT,       -- ok | error | blocked_quota
  created_at
)

-- 요금제·구독
plans (
  id, code UNIQUE,                           -- free | team | business | enterprise
  name, price_monthly_krw,
  max_users INT, max_sites INT, max_projects INT,
  ai_monthly_budget_usd NUMERIC, ai_enabled BOOLEAN,
  features JSONB                             -- 예: {"excel_report": true, "audit_export": true}
)
subscriptions (
  id, org_id UNIQUE, plan_id, status,        -- trialing | active | past_due | canceled
  current_period_start, current_period_end,
  billing_customer_id, billing_subscription_id,   -- 결제사 연동용 (후속)
  created_at, updated_at
)

-- 회사별 설정 (기존 app_settings 를 회사 단위로)
org_settings ( org_id, key, value, updated_at, PRIMARY KEY (org_id, key) )
```

### 3.2 기존 테이블 변경 (컬럼 추가만, 삭제·이름변경 없음)

| 대상 | 추가 컬럼 | 비고 |
|---|---|---|
| 업무 테이블 22개 (`sites`, `projects`, `capex_items` … `replacement_plans`) | `org_id UUID NOT NULL` | 자식 테이블에도 **직접** 저장 (RLS 를 조인 없이 단순·빠르게) |
| 위 22개 | `version INT NOT NULL DEFAULT 1` | 동시 수정 충돌 감지 |
| 위 22개 | `created_by`, `updated_by` (→ users), `updated_at` | 누가 수정했는지 화면 표시 |
| `sites`, `projects` 등 주요 테이블 | `deleted_at` (선택) | 삭제 → 휴지통 30일 보관 후 영구 삭제 (실수 복구) |
| 기준코드 4개 (`industries`, `facility_types`, `cost_categories`, `equipment_types`) | `org_id UUID NULL` | **NULL = 공통 기본값** (모든 회사가 봄), 값 있음 = 그 회사 전용 추가 항목 |
| `fx_rates` | 변경 없음 (전역 환율) | 회사별 환율 덮어쓰기가 필요하면 `org_id NULL 허용` 으로 같은 방식 확장 |
| `app_settings` | 유지 (플랫폼 전역 설정) | 회사 설정은 `org_settings` |
| `is_demo` | 유지 | 신규 회사 "샘플 데이터 체험" 에 그대로 활용 |

**UNIQUE 제약 변경 (회사 간 이름 중복 허용)**
| 현재 | 변경 |
|---|---|
| `sites.name UNIQUE` | `UNIQUE (org_id, name)` |
| 기준코드 `name UNIQUE` | 공통: `UNIQUE (name) WHERE org_id IS NULL` · 회사: `UNIQUE (org_id, name)` |
| `equipment_systems UNIQUE (site_id, name)` 등 자식 테이블 제약 | 그대로 (상위가 이미 회사 안) |

**정합성 보장:** 자식 행의 `org_id` 는 부모와 같아야 함 → 복합 외래키 `(project_id, org_id) REFERENCES projects (id, org_id)` 로 DB 가 강제 (다른 회사 프로젝트에 CAPEX 를 붙이는 것이 구조적으로 불가능).

**인덱스:** 업무 테이블마다 `(org_id, <주요 조회 컬럼>)` 복합 인덱스.

### 3.3 RLS 정책 (예시)
```sql
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects FORCE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON projects
  USING      (org_id = current_setting('app.org_id')::uuid)
  WITH CHECK (org_id = current_setting('app.org_id')::uuid);

-- 기준코드: 공통값 + 우리 회사값 조회, 쓰기는 우리 회사값만
CREATE POLICY lookup_read  ON cost_categories FOR SELECT
  USING (org_id IS NULL OR org_id = current_setting('app.org_id')::uuid);
CREATE POLICY lookup_write ON cost_categories FOR ALL
  USING (org_id = current_setting('app.org_id')::uuid)
  WITH CHECK (org_id = current_setting('app.org_id')::uuid);
```
- `app.org_id` 가 설정되지 않으면 `current_setting` 오류 → **아무 데이터도 보이지 않음** (안전한 기본값)
- 현장별 제한(`site_scope='selected'`)은 1단계에서 앱 계층에서 적용, 필요 시 RLS 로 확장

### 3.4 기존 데이터 이전 (호환성)
1. 신규 테이블 생성 → 2. 기존 업무 테이블에 컬럼 추가 (`org_id` NULL 허용 상태)
3. "기본 회사" 1개 생성 → 기존 모든 행의 `org_id` 를 그 회사로 채움 → 4. `NOT NULL`·제약·RLS 적용
5. 행 수·금액 합계 검증 (기존 `migrate_to_postgres` 와 같은 방식)
- 기존 사용자는 "기본 회사" 의 Admin 으로 등록 → **현재 데이터·계산 결과 그대로 사용**
- 로컬 개인용(SQLite) 실행은 "회사 1개·로그인 없음" 모드로 계속 지원 (RLS 대신 단일 회사 고정)

---

## 4. 회사·현장 구조

```
Organization (회사)  ── 요금제, 설정, 사용자
 ├─ Site (현장/사업장)          ← 기존 sites  : 위치, 산업, 시설유형, 유틸리티, 설비
 │   ├─ Project (투자사업)      ← 기존 projects : CAPEX, 대안, 리스크, 계약, 일정, EVM
 │   ├─ Equipment systems       ← 설비 · LCC · O&M · 교체계획
 │   └─ Energy / Utility        ← 에너지 비용·사용량, 용량 검토
 └─ 회사 공통 기준코드 (원가분류·설비유형 등, 공통 기본값 + 회사 추가)
```
- 사용자가 말한 "현장(Project)" 은 이 앱에서 **Site(현장) 와 그 아래 Project(투자사업)** 두 단계로 이미 존재 → 새 계층을 만들지 않고 기존 구조를 회사 아래에 둠
- 현장 생성·수정·보관(archive)은 Admin, 현장 안의 사업 데이터 입력은 Editor
- 산업 중립: 회사가 가입 시 산업을 고르지 않아도 됨. 현장마다 산업·시설유형을 선택하며, 목록은 공통 기본값 + 회사가 직접 추가한 값 (자동차·반도체·데이터센터·물류 등 어떤 산업도 동일한 화면·계산)

---

## 5. 사용자 권한 구조

### 5.1 역할
| 역할 | 범위 | 대상 |
|---|---|---|
| **Platform Admin** | 전체 서비스 (운영사) | 서비스 운영자 1~2명. 회사 데이터 **내용은 기본적으로 열람 불가**, 지원 요청 시 기록이 남는 임시 접근만 |
| **Admin** (회사 관리자) | 자기 회사 전체 | 회사 담당 책임자 |
| **Editor** (편집자) | 자기 회사의 허용된 현장 | 실무 담당자 |
| **Viewer** (조회자) | 자기 회사의 허용된 현장, 읽기 전용 | 경영진·협력사·감사 |

### 5.2 권한표
| 기능 | Admin | Editor | Viewer |
|---|:-:|:-:|:-:|
| 6개 메뉴 조회 (대시보드·Facility Intelligence 등) | O | O (허용 현장) | O (허용 현장) |
| 현장 생성·수정·보관 | O | X | X |
| 투자사업·CAPEX·대안·리스크·계약·일정·설비·LCC 등 등록/수정 | O | O | X |
| 데이터 삭제 | O | 본인 작성분만 (설정으로 변경 가능) | X |
| 휴지통 복구 | O | X | X |
| Excel 보고서·CSV 내보내기 | O | O | 설정 (기본 X) |
| AI Assistant | O | O | 설정 (기본 X) |
| 기준코드 추가(원가분류·설비유형 등) | O | X | X |
| 사용자 초대·역할 변경·비활성화 | O | X | X |
| 변경 이력 조회 | O | 자기 현장 | X |
| AI 사용량·요금제·결제 | O | X | X |
| 샘플(DEMO) 데이터 로드·삭제 | O | X | X |

- 회사에는 **항상 Admin 이 1명 이상** (마지막 Admin 의 강등·탈퇴 차단)
- 권한 판단은 **서버 측 함수 한 곳** (`require(role, site_id)`) 에서만 → 화면에서 버튼을 숨기는 것은 편의일 뿐, 저장 함수에서도 다시 검사

### 5.3 초대 흐름
```
Admin: 이메일 + 역할 + (현장 선택) 입력 → invitations 생성, 7일 유효 링크 발송
초대받은 사람: 링크 클릭 → Google 로그인 → 로그인 이메일 = 초대 이메일 확인 → memberships 생성
```
- 이메일 불일치·만료·취소된 초대는 거부
- 회사 도메인 자동 가입(예: @company.com 은 Viewer 로 자동 합류)은 선택 기능 (Business 이상)
- 메일 발송: 트랜잭션 메일 서비스 (SendGrid / Amazon SES 등) — 초기에는 링크 복사 방식으로 대체 가능

---

## 6. 인증 (Google 로그인)

| 항목 | 설계 |
|---|---|
| 방식 | Streamlit 내장 `st.login("google")` (OIDC, Streamlit 1.42+, `Authlib` 패키지) |
| 설정 | Google Cloud Console 에서 OAuth 클라이언트 생성 → Client ID/Secret, cookie secret 을 **Secrets 에만** 저장 |
| 사용자 식별 | `st.user.email`, `st.user.sub` → `users` 테이블과 매칭 (최초 로그인 시 생성) |
| 회사 선택 | 소속 회사가 1개면 자동, 여러 개면 로그인 후 회사 선택 화면 → 세션에 `org_id` 저장 |
| 미소속 사용자 | "초대가 필요합니다" 또는 "새 회사 만들기(셀프 가입)" 화면 |
| 로그아웃 | `st.logout()` |
| 향후 확장 | Microsoft(회사 계정) OIDC 추가, Enterprise 고객용 SAML SSO (별도 인증 서비스 필요 가능) |
| 주의 | Google 로그인은 "그 이메일의 주인" 만 증명 → 회사 소속·권한은 반드시 `memberships` 로 판단 |

---

## 7. 동시 수정 충돌 방지 · 변경 이력

### 7.1 낙관적 잠금 (version)
```
화면 열 때   : 행과 함께 version=5 를 읽어 둠
저장할 때    : UPDATE … SET …, version = version + 1
               WHERE id = :id AND org_id = :org AND version = 5
결과 0건     : "다른 사용자(홍길동, 14:02)가 먼저 수정했습니다" + 최신 값 보기 / 내 값으로 다시 저장 선택
```
- 잠금을 오래 잡지 않으므로 여러 명이 동시에 작업해도 느려지지 않음
- 기존 계산 함수에는 영향 없음 (저장 직전 단계만)
- 일괄 계산 결과 저장(예: CAPEX 합계 갱신)은 한 트랜잭션으로 처리

### 7.2 변경 이력 (audit_log)
- 모든 등록·수정·삭제를 DB 접근 계층에서 기록 (화면 6개 각각 수정할 필요 없음)
- 기록 내용: 사용자, 시각, 테이블·행, 변경된 컬럼의 이전 값/새 값
- 화면: 각 항목의 "변경 이력" 보기, 관리자 화면에서 기간·사용자·현장별 검색, CSV 내보내기
- 보관: 요금제별 (Team 1년, Business 3년 등). 이력은 수정·삭제 불가(추가만)

---

## 8. AI 사용량 관리

| 항목 | 설계 |
|---|---|
| API Key | 운영사 키 1개를 서버 Secrets 에 보관 (회사·사용자에게 노출 없음) |
| 기록 | 호출마다 `ai_usage` 에 회사·사용자·기능·모델·입출력 토큰·비용 저장 (응답의 usage 값 사용) |
| 한도 | 요금제의 월 AI 예산(`ai_monthly_budget_usd`) → 호출 전 이번 달 합계 확인, 초과 시 차단 + 안내 |
| 경고 | 80%·100% 도달 시 회사 Admin 에게 화면 알림 |
| 사용자별 제한 | 회사 Admin 이 사용자별 일일 횟수 제한 가능 (선택) |
| 비용 통제 | Anthropic 콘솔에서 운영사 전체 월 한도도 별도 설정 (이중 안전장치) |
| 데이터 | AI 에 보내는 데이터는 **현재 회사 데이터만** (조회 계층이 이미 회사 범위로 제한) |
| 확장 | Enterprise: 회사 자체 API Key 연결 옵션 (그 회사 요금으로 과금) |

---

## 9. 화면 구성

### 9.1 기존 6개 메뉴 (유지)
Executive Dashboard · **Facility Intelligence** · Investment Planning · Engineering Review · Project Management · Facility Lifecycle
- 계산·차트·표는 그대로. 보이는 데이터가 "현재 회사 + 허용 현장" 으로 제한될 뿐
- 권한에 따라 등록/수정/삭제 버튼 표시 여부만 달라짐 (Viewer 는 읽기 전용 표시)
- 상단(사이드바)에 **회사명 · 내 역할 · 회사 전환 · 로그아웃** 추가

### 9.2 신규 화면
| 화면 | 사용자 | 내용 |
|---|---|---|
| 로그인 | 전체 | Google 로그인 버튼, 서비스 소개 |
| 회사 선택 / 새 회사 만들기 | 로그인 사용자 | 소속 회사 목록, 셀프 가입(회사명·기본 통화) → 무료 체험 시작 |
| 초대 수락 | 초대받은 사람 | 회사·역할 확인 후 합류 |
| **회사 설정 (Admin)** | 회사 관리자 | ① 사용자: 목록·초대·역할 변경·현장 지정·비활성화 ② 현장 관리 ③ 기준코드 ④ 변경 이력 ⑤ AI 사용량 그래프·한도 ⑥ 요금제·구독 ⑦ 데이터 내보내기 |
| **플랫폼 관리 (Platform Admin)** | 운영사 | 회사 목록(상태·요금제·사용자 수·데이터 크기·AI 사용량), 회사 정지/재개, 요금제 변경, 전체 AI 비용, 시스템 상태. **회사 업무 데이터 내용은 표시하지 않음** |
| 내 계정 | 전체 | 이름, 소속 회사, 로그아웃 |

모바일: 기존 반응형 규칙(접이식 메뉴, 44px 터치) 을 신규 화면에도 동일 적용. 관리 화면의 표는 좌우 스크롤.

---

## 10. 유료 구독 확장 설계

| 요금제 (안) | 월 요금 (안) | 사용자 | 현장 | AI | 기능 |
|---|---|---|---|---|---|
| Free / 체험 | 0 (14~30일 또는 영구 소형) | 3 | 1 | 소량 또는 X | 6개 메뉴 전체 |
| Team | 회사당 약 10~20만원 | 10 | 10 | 월 예산 포함 | 변경 이력 1년, Excel 보고서 |
| Business | 약 50만원~ | 50 | 무제한 | 확대 | 현장별 권한, 도메인 자동 가입, 이력 3년 |
| Enterprise | 협의 | 무제한 | 무제한 | 자체 키 가능 | 전용 DB/인스턴스, SSO, 국내 리전, SLA |

(요금은 사업 판단용 예시이며 확정값 아님)
- 한도 검사는 `plans` 값을 읽어 한 곳에서 수행 → 요금제 변경 = 데이터 수정만, 코드 수정 불필요
- 결제: 국내 고객 중심이면 토스페이먼츠 등 정기결제, 해외 포함이면 Stripe. 결제사 웹훅 → `subscriptions` 상태 갱신
- 미납(past_due) → 일정 기간 후 **읽기 전용** 전환 (데이터 삭제 아님), 해지 → 보관 기간 후 삭제 + 사전에 전체 내보내기 제공

---

## 11. 기술 구조 · 플랫폼

```
브라우저(PC·모바일) ─HTTPS─▶ 앱 서버 (Streamlit, 컨테이너 2대 이상)
                               │  Google OIDC 로그인
                               │  연결 풀 (psycopg_pool)
                               ▼
                         관리형 PostgreSQL (자동 백업·PITR, RLS)
                               │
                 Anthropic API (서버 키)   메일 발송   결제사(후속)
```
| 항목 | 판단 |
|---|---|
| Streamlit 유지 | 기존 6개 메뉴·계산을 그대로 살리는 가장 빠른 길. 수십~수백 명 동시 사용까지 서버 대수 증가로 대응 |
| Streamlit 한계 | 접속자마다 서버 메모리 사용·상시 연결 → 수천 명 규모나 외부 공개 API 가 필요해지면 **계산 로직(`services/`)은 그대로 두고** 화면을 별도 웹 프레임워크로 교체하는 단계 검토 |
| Community Cloud | SaaS 운영에는 **부적합** (잠자기, 단일 인스턴스, SLA 없음) → 데모·개발 확인용으로만 |
| 운영 플랫폼 | 초기: Render·Railway·Fly.io 등 컨테이너 PaaS / 성장: AWS·GCP·Azure·NCP (국내 리전·보안 인증 요구 시) |
| 연결 풀 | 현재 "세션당 연결 1개" → 공용 풀로 변경, 요청마다 `SET LOCAL app.org_id` |
| 백업 | 관리형 DB 의 일일 백업 + 시점 복구(PITR) 7일 이상. 회사 단위 내보내기(CSV/Excel) 제공 |
| 모니터링 | 오류 추적(Sentry 등), 가동 감시, 느린 쿼리 확인 |
| 보안 | 비밀값은 플랫폼 Secrets, DB 계정 분리(앱/마이그레이션), HTTPS, 의존성 취약점 점검, 개인정보 처리방침·이용약관 |

---

## 12. 개발 순서

| 단계 | 내용 | 결과물 | 예상 기간* |
|---|---|---|---|
| **0. 기반 정리** | 테스트 보강(회사 격리 테스트 틀), 연결 풀, 불필요 파일 삭제, DB 마이그레이션 도구(버전 관리) 도입 | 기존 기능 그대로 + 구조 준비 | 1주 |
| **1. 인증** | Google 로그인, `users`, 로그인 없으면 접근 불가 | 로그인한 사람만 사용 | 1주 |
| **2. 회사·격리** ★핵심 | `organizations`·`memberships`, 업무 테이블 `org_id`, UNIQUE 변경, RLS, 기존 데이터 → 기본 회사 이전, DB 접근 계층 회사 범위 적용 | 회사별 완전 분리. **격리 테스트 전 테이블 통과가 완료 조건** | 2~3주 |
| **3. 권한·초대** | Admin/Editor/Viewer, 현장별 제한, 초대 링크, 화면 버튼 제어 | 회사 관리자가 직접 사용자 관리 | 1~2주 |
| **4. 충돌·이력** | `version` 낙관적 잠금, `audit_log`, 휴지통 | 동시 수정 경고, 변경 이력 화면 | 1~2주 |
| **5. 관리 화면** | 회사 설정 화면, 플랫폼 관리 화면, 셀프 가입 | 운영 가능한 SaaS 형태 | 1~2주 |
| **6. AI 사용량** | `ai_usage`, 월 한도, 사용량 화면 | 회사별 AI 비용 통제 | 1주 |
| **7. 운영 준비** | 운영 환경 구축, 백업·모니터링, 부하 테스트, 보안 점검, 약관 | 시범 고객(베타) 오픈 | 1~2주 |
| **8. 유료화** | `plans`·`subscriptions` 한도 적용, 결제 연동 | 유료 구독 시작 | 2~3주 |

\* 1인 개발 기준 대략치. 합계 약 **3~4개월** (8단계 제외 시 약 2.5~3개월).
각 단계 완료 조건: 기존 테스트 전체 통과 + 신규 테스트 통과 + 6개 메뉴 실제 브라우저 확인. 단계마다 배포 전 승인.

---

## 13. 예상 비용 (월, 대략치 — 계약 전 요금 페이지 재확인 필요)

| 항목 | 개발·시범 (회사 1~3곳) | 초기 운영 (회사 ~20곳, 사용자 ~200명) | 성장 (회사 100곳+) |
|---|---|---|---|
| 앱 서버 | $0~25 | $25~100 (2대) | $200~600 |
| PostgreSQL (관리형, 백업 포함) | $0~25 | $25~100 | $150~500 |
| 메일 발송 | $0 | $0~20 | $20~100 |
| 오류 추적·모니터링 | $0 | $0~30 | $50~150 |
| 도메인 | 약 $1~2 | 약 $1~2 | 약 $1~2 |
| AI (Claude API) | 사용량 비례 | 사용량 비례 — **요금제 한도로 회사별 상한** | 사용량 비례 |
| **합계 (AI 제외)** | **약 $0~50** | **약 $50~250** | **약 $400~1,300** |

별도 고려 비용: 결제 수수료(결제액의 약 3% 내외), 법무(약관·개인정보 처리방침), 보안 인증(대기업 고객이 요구 시 ISMS 등 — 비용 큼), 고객 지원 인력.

---

## 14. 위험 요소와 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 회사 간 데이터 노출 | 치명적 | RLS + 앱 필터 이중 차단, 전 테이블 격리 테스트를 배포 조건으로 |
| 기존 데이터 이전 실패 | 높음 | 기본 회사로 이전 후 행 수·합계 검증, 실패 시 전체 취소(트랜잭션), 사전 백업 |
| 계산 결과 변경 | 높음 | `services/` 수정 금지 원칙, 기존 계산 테스트 전부 유지·통과 |
| Streamlit 확장 한계 | 중간 | 서버 대수 증가로 대응, 한계 도달 시 화면 계층만 교체 (계산·DB 재사용) |
| AI 비용 폭증 | 중간 | 회사별 월 한도 + 운영사 전체 한도 |
| 운영사 관리자 권한 남용 우려 | 중간 | 플랫폼 관리 화면에서 업무 데이터 비표시, 지원 접근 시 기록·회사 통지 |
| 개인정보 (이메일·이름) | 중간 | 최소 수집, 처리방침, 탈퇴 시 삭제 |

---

## 15. 결정이 필요한 사항
1. 운영 플랫폼: 초기 PaaS (Render 등) vs 처음부터 대형 클라우드 (국내 리전 필요 여부)
2. 셀프 가입 허용 여부 (누구나 회사 생성) vs 운영자가 회사를 만들어 주는 방식
3. Editor 의 삭제 권한 기본값 (본인 작성분만 / 전부 / 불가)
4. 현장별 권한 제한을 1차 범위에 포함할지
5. 결제 대상 (국내 위주 → 토스페이먼츠 / 해외 포함 → Stripe)
6. 로컬 개인용(ZIP·SQLite) 버전을 계속 함께 유지할지

이 설계서 승인 후 0단계부터 진행하며, 각 단계는 코드 변경 전 범위를 다시 확인받습니다.
