# articlepush DB schema

MySQL 8.0, DB `articlepush`, 단일 테이블 `articles` 에 여러 회사 공존(`company` 컬럼으로 구분).
접속 정보는 **환경변수**로만 전달(코드/문서에 비밀 하드코딩 금지):
`DB_HOST`, `DB_PORT`(기본 3306), `DB_USER`, `DB_PASS`, `DB_NAME`(기본 articlepush).
`pymysql` 로 직접 연결(외부 포트가 열려 있으면 로컬 PC 에서도 가능).

```sql
CREATE DATABASE IF NOT EXISTS articlepush CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE articles (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  company       VARCHAR(40)  NOT NULL,   -- 고려아연 / 홈플러스 / ...
  seq           INT,                     -- 회사별 원본 행번호(CSV no)
  related       VARCHAR(8),              -- 관련 / 무관
  category      VARCHAR(48),
  published_at  VARCHAR(20),             -- 원본 문자열 'YYYY-MM-DD[ HH:MM]'
  published_dt  DATETIME      NULL,      -- 파싱된 시각(시계열 분석용)
  press         VARCHAR(120),
  reporter      VARCHAR(200),
  title         VARCHAR(600),
  body          LONGTEXT,
  chars         INT,
  url           VARCHAR(768),
  naver_url     VARCHAR(768),
  image         VARCHAR(1000),
  summary       TEXT,
  KEY idx_company  (company),
  KEY idx_related  (related),
  KEY idx_category (category),
  KEY idx_pub      (published_dt),
  KEY idx_press    (press),
  KEY idx_comp_url (company, url(255))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

- 적재 계정은 CREATE/DROP/INDEX 권한 필요. 자격증명은 환경변수(`DB_*`)로 주입.
- 적재는 회사별 **DELETE WHERE company=? → 재INSERT** 로 멱등. `id` 는 auto 라 회사 간 충돌 없음.
- 분석 예: `SELECT DATE(published_dt) d, COUNT(*) FROM articles WHERE company='홈플러스' AND related='관련' GROUP BY d ORDER BY d;`
