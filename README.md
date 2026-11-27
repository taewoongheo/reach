# reach

레퍼런스 리서치부터 제작, 게시, 성과 수집까지 이어지는 AI 콘텐츠 유통 자동화.

> 지금은 개발 환경만 준비된 상태입니다. 기능은 아직 없습니다.

## 구조

```
reach/
├─ server/             Python 3.12 · FastAPI (LangGraph, MCP 예정)
├─ web/                Next.js · React · TypeScript · Tailwind CSS
├─ bench/              (예정) 서빙 벤치마크와 부하 재생 스크립트
├─ docs/               명세와 결정 기록
├─ docker-compose.yml  로컬 PostgreSQL
└─ CHANGELOG.md        변경마다 전후 수치
```

## 준비물

- [uv](https://docs.astral.sh/uv/)
- Node.js 22 이상, pnpm (corepack)
- Docker

## 실행

DB 접속 정보는 `.env`가 없으면 docker compose의 기본값(사용자·비밀번호·DB 모두 `reach`, 포트 5432)을 씁니다.

```bash
docker compose up -d db
```

```bash
cd server && uv sync
```

```bash
cd web && pnpm install && pnpm dev
```
