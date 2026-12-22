# HistoryCart

Personal Grocery Decision Agent

[English](README.en.md) · [LangChain Deep Agents 버전](https://github.com/sihunwang-skala/historycart-deep-agent)

## ▶ 지금 바로 써 보기

<p align="center">
  <a href="https://historycart-agent.onrender.com/"><img alt="고객 화면 열기" src="https://img.shields.io/badge/%E2%96%B6%20고객%20화면%20열기-c2185b?style=for-the-badge" width="320"></a>
  &nbsp;&nbsp;
  <a href="https://historycart-agent.onrender.com/admin"><img alt="관리자 콘솔" src="https://img.shields.io/badge/관리자%20콘솔-444444?style=for-the-badge" width="190"></a>
</p>

<p align="center"><b><a href="https://historycart-agent.onrender.com/">historycart-agent.onrender.com</a></b><br>설치 없이 바로 됩니다. 무료 서버라 첫 접속은 1분 정도 걸릴 수 있습니다.</p>


HistoryCart는 소비자의 반복적인 식료품 구매 과정과 기존 Personal AI Agent의 이용 과정에서 발생하는 15가지 Pain Points를 줄이기 위해 설계한 개인 맞춤형 쇼핑 Agent입니다. 구매 이력과 개인 선호를 활용해 장보기를 미리 준비하고, 상품 중심 UI를 통해 반복 검색과 자연어 입력의 부담을 줄입니다.

Task-aware, Model-aware Hybrid Orchestration을 기반으로 사용자 요청의 의도와 복잡도, 모델별 실행 정책에 따라 Code, Workflow, Single Agent, Multi-Agent 중 적합한 실행 방식을 선택합니다. 필요한 경우에만 전문 Agent를 동적으로 구성하고 협업시켜 응답 품질, Latency, Cost를 고려한 효율적인 구매 판단을 지원합니다.

### 데모 영상

▶ [한국어 (6분 23초)](submission/demo.mp4) | [English (6분 3초)](submission/demo_en.mp4)

### 한국어·영어 화면

화면 오른쪽 위의 **English / 한국어** 버튼으로 바꿉니다. 주소 끝에 `?lang=en`을 붙여도 됩니다. 저장된 번역(`data/i18n/en.json`)을 먼저 쓰고, 새로 생긴 문장만 모델이 번역합니다.

### 지켜보는 에이전트 (`/agent`)

가격·재고·예산이 바뀌었을 때만 알려 줍니다. 목록을 준비해 두고, 고객이 승인해야 실행합니다. 새 정보가 없으면 모델을 부르지 않고 조용히 있습니다.

### 서비스 체험

모든 구성 요소가 컴퓨터 한 대에서 실행됩니다. [13장](#13-설치-및-실행-방법)대로 실행한 뒤 아래 화면을 열어 주세요.

| 화면 | 주소 |
|---|---|
| 대화 화면 | http://localhost:8787/ |
| 쇼핑 화면 | http://localhost:8787/shop |
| PC 쇼핑 화면 | http://localhost:8787/shop?wide=1 |
| 관리자 콘솔 (실행 과정 확인) | http://localhost:8787/admin |

| 항목 | 내용 |
|---|---|
| 상품 카테고리 | 식료품 (반복 구매 상품) |
| 핵심 고객 | 가정의 식료품 구매를 주로 담당하는 한국의 35–50세 여성 |
| Tech Stack | Python, FastAPI, Claude Agent SDK, OpenAI Responses API, React |
| 구현 규모 | 9개 분야, 66가지 장보기 요청, 12가지 개인화 기준, 13개 운영 Agent/LLM Worker 역할, 5가지 상위 실행 방식(Single의 두 경로 구분 시 6개), 1개 Custom Orchestrator |
| 검증 결과 | 서버 자동 테스트 360/360, 화면 테스트 16/16, 실제 모델(OpenAI) 실행 방식 배정 13/14, 요청하지 않은 장바구니 변경 0건 |

### 주요 화면

<table>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/chat-home.png" width="270" alt="미리 챙긴 장바구니"><br><sub>미리 챙긴 장바구니</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/chat-answer.png" width="270" alt="말로 장보기"><br><sub>말로 장보기</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/budget.png" width="270" alt="말 한마디로 예산 맞추기"><br><sub>말 한마디로 예산 맞추기</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/store-compare.png" width="270" alt="매장 가격 비교"><br><sub>매장 가격 비교</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/news.png" width="270" alt="가격에 영향을 주는 기사"><br><sub>가격에 영향을 주는 기사</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/ideas.png" width="270" alt="66가지 장보기 아이디어"><br><sub>66가지 장보기 아이디어</sub></td>
</tr>
<tr>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/my-criteria.png" width="270" alt="말로 정하는 내 정보 12가지"><br><sub>말로 정하는 내 정보 12가지</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/learned.png" width="270" alt="구매 기록에서 알게 된 것"><br><sub>구매 기록에서 알게 된 것</sub></td>
<td align="center" valign="top" width="33%"><img src="docs/screenshots/purchase-history.png" width="270" alt="구매 기록"><br><sub>구매 기록</sub></td>
</tr>
</table>

<img src="docs/screenshots/admin-traces.png" width="830" alt="관리자 콘솔: 실행 과정 확인"><br><sub>관리자 콘솔: 실행 과정 확인</sub>

### 요구사항 대응

| 요구사항 | 구현 | 확인할&nbsp;곳 |
|---|---|---|
| Run all components on one computer | FastAPI 서버 하나가 API와 React 화면을 함께 제공합니다. 데이터는 로컬 파일이며 외부 호출은 모델 API가 중심입니다 | `server/app.py`, [13장](#13-설치-및-실행-방법) |
| Build the orchestration layer from scratch | 작업 계획, DAG 스케줄러, 위임 계약, 도구 권한, 실행 상한, 검증, 재계획을 직접 구현했습니다. Orchestration Layer는 외부 오케스트레이션 프레임워크에 의존하지 않으며 Worker 실행에는 Claude Agent SDK를 사용합니다 | `server/orchestrator/`, [1장](#1-ai-agent-및-orchestration-설계) |
| Build at least two workers with the Claude Agent SDK | 요청 분석, 구매 패턴, 상품 및 가격의 3개 워커를 Claude Agent SDK로 실행합니다. 기본 실행 방식입니다 | `server/workers.py`, `server/adapters/claude_adapter.py` |
| Complete at least one workflow with three or more steps and two or more workers | "이번 주 장보기 준비해 줘" 한 번에 계획 → 구매 패턴 워커와 상품 및 가격 워커 동시 실행 → 검증(필요 시 재계획)이 이어집니다. 조건을 말로 덧붙인 요청은 요청 분석 워커가 먼저 읽습니다 | [1.6](#16-dependency-aware-scheduling과-parallel-execution), [1.7](#17-실제-실행-사례) |
| Provide visibility into the orchestration process and outcome | 대화 화면은 진행 단계를 보여 주고, 관리자 콘솔은 작업 계획, 워커 간 전달, 도구 호출, 재시도, 사용량을 보여 줍니다. 결과에는 담은 이유와 보류 이유가 붙습니다 | http://localhost:8787/admin#traces |
| Include a chat interface | 요청을 보내고 결과를 상품 카드로 확인하는 대화 화면입니다 | http://localhost:8787/, `frontend/` |
| Source code | Python 서버와 React 화면 전체 | `server/`, `frontend/`, `tests/` |
| Setup and run instructions | 설치, 실행, 평가 재현 방법 | [13장](#13-설치-및-실행-방법), `.env.example` |

### 목차

1. [AI Agent 및 Orchestration 설계](#1-ai-agent-및-orchestration-설계)
2. [실험 및 검증 결과](#2-실험-및-검증-결과)
3. [시장 분석 및 카테고리 선정 근거](#3-시장-분석-및-카테고리-선정-근거)
4. [고객 및 Personal AI Agent 문제: 15 Pain Points](#4-고객-및-personal-ai-agent-문제-15-pain-points)
5. [타깃 고객 및 페르소나](#5-타깃-고객-및-페르소나)
6. [제품 설계 및 차별점](#6-제품-설계-및-차별점)
7. [핵심 기능 및 66가지 장보기 아이디어](#7-핵심-기능-및-66가지-장보기-아이디어)
8. [대표 서비스 시나리오](#8-대표-서비스-시나리오)
9. [데이터 확보 및 활용 전략](#9-데이터-확보-및-활용-전략)
10. [기술적 문제 해결과 성과](#10-기술적-문제-해결과-성과)
11. [실제 고객 대상 실험 설계](#11-실제-고객-대상-실험-설계)
12. [향후 발전 방향](#12-향후-발전-방향)
13. [설치 및 실행 방법](#13-설치-및-실행-방법)
14. [프로젝트 상세 문서](#14-프로젝트-상세-문서)

## 1. AI Agent 및 Orchestration 설계

**Task-aware, Model-aware Hybrid Orchestration**

목표는 고객 요청의 처리 품질을 확보하면서 불필요한 모델 호출, 응답 지연과 비용을 줄이는 것입니다. 재현성이 필요한 계산과 실행 통제는 코드가, 의미 해석과 복합 판단은 Agent가 담당합니다. Multi-Agent를 기본값으로 두지 않고 비교 실험을 통해 실행 정책을 결정했습니다.

Semantic Router가 질문의 특성과 모델별 정책에 따라 5가지 상위 실행 방식(Single의 두 경로를 구분하면 6가지)을 선택합니다. 협업이 필요한 경우 7개 전문 Agent를 포함한 13개 Agent/LLM 역할 중 필요한 역할만 구성합니다. Adaptive 방식은 중간 결과에 따라 후속 작업을 조건부 위임하고, Parallel 방식은 독립 작업을 분할합니다. Dependency-aware Scheduler, Tool 권한, 실행 예산, Validation 및 Consent Gate로 실행을 통제하며, Execution Trace를 통해 배정 근거와 실행 과정을 확인할 수 있습니다.

### 1.1 전체 아키텍처

```mermaid
flowchart TB
  UI["React UI<br/>Admin Console"] --> API["FastAPI / SSE"]
  API --> SR["Semantic Router"]
  subgraph ORC["Custom Orchestrator"]
    SR --> SEL["Strategy<br/>Selector"]
    SEL --> SCH["Planner<br/>DAG Scheduler"]
    SCH --> VAL["Validation"]
    VAL --> GATE["Consent Gate"]
  end
  SCH --> CODE["Deterministic Code"]
  SCH --> WF["Workflow"]
  SCH --> ONE["Single Agent"]
  SCH --> PAR["Parallel Multi-Agent"]
  SCH --> ADA["Adaptive Multi-Agent"]
  WF --> POOL["13개 Agent/LLM 역할"]
  ONE --> POOL
  PAR --> POOL
  ADA --> POOL
  POOL --> TOOL["Scoped Tools"]
  TOOL --> DATA[("구매 이력 / Memory<br/>상품 / 참고 데이터")]
  POOL --> R["Runtime<br/>Adapter"]
  R --> CL["Claude Agent SDK (기본)"]
  R --> OA["OpenAI Responses API"]
  GATE --> OUT["답변 / 장바구니"]
  ORC -.-> TR["Execution Trace"]
  TR -.-> UI
```

Worker 정의는 하나이고 Runtime Adapter가 **Claude Agent SDK(기본)** 또는 OpenAI Responses API(`AI_PROVIDER=openai`)로 실행합니다. 아래 모델은 성능을 측정한 OpenAI 설정입니다.

### 1.2 Agent 구성: 13개 역할과 Tool 권한

| # | 역할 | 책임 | Tool&nbsp;권한 | 모델(GPT-6) |
| ---: | --- | --- | --- | --- |
| 1 | Intent (Semantic Router) | 의도, 질문 유형, 구매 조건 추출 | 없음 | luna |
| 2 | Purchase | 재구매 후보와 개인 구매 패턴 | `get_user_context`, `get_purchase_history`, `analyze_purchase_patterns` | luna |
| 3 | Product | 상품, 가격 비교, 대체 상품 | `get_product_offer`, `search_products`, `get_price_history`, `find_substitutes` | terra |
| 4 | Market Researcher | 저장 기사, 관측 가격 변화, 매장 조사 가격 | `read_news`, `get_price_changes`, `get_survey_price` | luna |
| 5 | Spending Analyst | 지출 변화를 가격, 수량, 품목으로 분해 | `get_monthly_spending`, `compare_spending` | luna |
| 6 | Preference Analyst | 구매 습관 변화와 저장한 선호 | `get_habits`, `get_saved_preferences` | luna |
| 7 | Family Coordinator | 가족 조건 조율 | `get_habits`, `get_saved_preferences`, `search_products` | luna |
| 8 | Meal Planner | 남은 재료 활용과 식단 | `get_probably_at_home`, `search_products` | luna |
| 9 | Nutrition Analyst | 영양 참고값 비교 | `get_nutrition`, `search_products` | luna |
| 10 | Shopping Scout | 상품 탐색과 대안 적합성 | `search_products` | terra |
| 11 | Coordinator | 담당 선택과 후속 Task 제안 | 없음 | terra |
| 12 | Synthesizer (Writer) | 검증된 조사 결과로 답 작성 | 없음 | terra |
| 13 | Generalist | 여러 영역을 한 Agent가 조회하고 판단 | 전문 조회 Tool 전체 (10개) | terra |

`luna`: `gpt-6-luna`, `terra`: `gpt-6.1-terra`.

병렬 인스턴스는 별도 역할로 세지 않습니다. Tool 권한은 [contracts.py](server/orchestrator/contracts.py)가 위임 시점과 호출 시점에 각각 확인합니다. Worker 정의: `server/workers.py`, 모델 설정: [server/models.py](server/models.py)

### 1.3 Custom Orchestrator 내부 구조

LangGraph 같은 Agent Framework 없이 직접 구현했습니다.

| 구성&nbsp;요소 | 역할 | 파일 |
|---|---|---|
| Router / Strategy | 질문 유형 판정과 실행 방식 선택 | `server/orchestrator/orchestrator.py`, `team.py` |
| Planner | Task와 의존 관계 구성 | `server/orchestrator/plan.py`, `team.py` |
| DAG Scheduler | 의존 검사, 동시 실행, 실행 중 Task 추가 | `server/orchestrator/scheduler.py` |
| Delegation Contract | Task별 입력 형식과 Tool 권한 | `server/orchestrator/contracts.py` |
| Tool Guard | 범위 확인, 시간 제한, 반복 호출 차단 | `server/orchestrator/execute_tool.py` |
| Budget / Policy | Worker, Tool 횟수, 시간, 토큰, 비용 상한, 재시도 | `server/orchestrator/policy.py` |
| Validation | 구매 조건, 숫자, 주장 검증 | `server/orchestrator/validate.py`, `checks.py` |
| Lifecycle / Trace | 완료, 부분 결과, 승인 필요 상태와 실행 기록 | `server/orchestrator/lifecycle.py` |

### 1.4 Semantic Routing과 Execution Strategy Selection

```mermaid
flowchart TB
  Q["고객 요청"] --> R{"규칙으로 끝나는가"}
  R -->|"조회, 목록 조작"| C["Deterministic Code"]
  R -->|"아니오"| S["Semantic Router: 뜻으로 질문 유형 판정"]
  S --> K["코드 확인: 문장과 대조"]
  K -->|"장보기 준비"| W["Workflow"]
  K -->|"why_and_fix"| A["Adaptive Multi-Agent"]
  K -->|"bulk_compare"| P["Parallel Multi-Agent"]
  K -->|"save_with_family, other"| G["Generalist Single Agent"]
  K -->|"단일 전문 영역"| O["Single Specialist"]
```

| 질문&nbsp;유형 | 실행&nbsp;방식 | 배정&nbsp;기준 | 대표&nbsp;요청 |
|---|---|---|---|
| 단순 조회, 목록 조작 | Deterministic Code | 정해진 계산과 조작 | 장바구니 총액 알려 줘 |
| 장보기 준비 | Workflow | 순서와 검증 절차를 미리 정할 수 있음 | 이번 주 장보기 준비해 줘 |
| `why_and_fix` | Adaptive Multi-Agent | 결과에 따라 필요한 담당이 달라짐 | 왜 더 썼는지 알려 주고 줄일 방법도 찾아 줘 |
| `bulk_compare` | Parallel Multi-Agent | 상품이 많고 서로 독립적 | 늘 사는 것들 다 비교해 줘 |
| `save_with_family`, `other` | Generalist Single Agent | 여러 영역이지만 한 번의 판단으로 가능 | 남편 좋아하는 건 두고 3만 원 덜 쓰고 싶어 |
| 단일 전문 영역 | Single Specialist | 볼 것이 하나 | 라면값 기사 있어? |

질문 유형은 표현이 아니라 뜻으로 판정합니다. 코드는 그 판정을 문장과 대조합니다. 뉴스 관련 걱정과 지출 원인 분석을 구분하고 구매 시점 판단을 대량 비교로 분류하지 않습니다. 배정 기준의 근거는 [2.2](#22-execution-strategy-비교-실험)의 비교 실험입니다.

### 1.5 Dynamic Agent Composition과 Conditional Delegation

원인 분석에서는 담당을 고정하지 않습니다. 코드가 지출 변화를 가격, 수량, 새 품목으로 분해하고 그 결과와 요청 내용으로 최대 4개 Agent를 구성합니다.

```mermaid
flowchart TB
  Q["식비 원인 + 해결책"] --> C["코드: 지출 변화 분해"]
  C -->|"항상"| S["Spending Analyst"]
  C -->|"가격 영향 1,000원 이상 또는 기사, 물가 언급"| M["Market Researcher"]
  C -->|"구매량, 새 품목 증가"| P["Preference Analyst"]
  C -->|"절약 요청"| A["Shopping Scout"]
  C -->|"가족, 식단, 영양 조건"| F["Family / Meal / Nutrition"]
  S --> V["근거, 숫자 검사"]
  M --> V
  P --> V
  A --> V
  F --> V
  V --> W["Synthesizer"]
```

선택한 담당과 제외한 담당, 그 이유는 관리자 콘솔의 **Conditional Delegation**에 표시됩니다. 규칙으로 담당을 정할 수 없는 요청은 Coordinator가 고르고, 중간 결과를 본 뒤 후속 Task를 최대 2회까지 추가합니다.

### 1.6 Dependency-aware Scheduling과 Parallel Execution

```mermaid
flowchart TB
  subgraph WF["장보기 Workflow"]
    AN["analyze"] --> HI["history"]
    AN --> SE["season"]
    SE --> OF["offers"]
    HI --> CH["check"]
    OF --> CH
    CH -. "조건 위반" .-> RP["replan"] --> RC["recheck"]
  end
```

- 실행 전에 중복 ID, 없는 선행 작업, 순환 의존을 검사합니다.
- 준비된 Task는 동시에 실행합니다. 목록 준비의 `history`와 `offers`가 그 예입니다.
- 선행 결과가 필요한 담당은 뒤에 시작합니다. 대안 탐색은 취향, 가족, 시장 조사 결과를 받은 뒤 실행합니다.
- 선행 작업이 실패하면 의존 Task는 `blocked`가 되고, 결과 정리는 확보된 결과로 진행합니다.
- 실행 중 Task를 추가할 수 있으며 Task 수에 상한이 있습니다.

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> running: 선행 작업 완료
  pending --> skipped: 불필요한 작업
  pending --> blocked: 선행 작업 실패
  running --> succeeded
  running --> failed: 재시도 후 실패
  succeeded --> [*]
  failed --> [*]
```

### 1.7 실제 실행 사례

아래는 실제 OpenAI 모델 실행 기록이며 [관리자 콘솔](http://localhost:8787/admin#traces)의 예시 기록에서 같은 구조를 볼 수 있습니다.

| 방식 | 고객&nbsp;요청 | 실행&nbsp;구성 | 시간(초) | 비용($) |
| --- | --- | --- | ---: | ---: |
| Adaptive | 저번 달보다 마트에서 돈을 더 쓴 것 같은데 왜 그런지 알려 주고 줄일 방법도 찾아 줘. | Intent → Spending + Preference (동시) → Shopping Scout → Writer | 15.2 | 0.063 |
| Parallel | 내가 늘 사는 것들 하나씩 다 비교해서 바꿀 만한 걸 알려 줘. | Intent → Purchase → Product ×4 (동시) → 코드 검증 | 18.5 | 0.186 |
| Generalist Single | 남편 좋아하는 건 그대로 두고 삼만 원만 덜 쓰고 싶어. | Intent → Generalist (답 검사 후 1회 재작성) | 23.3 | 0.074 |

```mermaid
sequenceDiagram
  actor U as 고객
  participant O as Orchestrator
  participant SP as Spending
  participant PR as Preference
  participant SC as Scout
  participant W as Writer
  U->>O: 왜 더 썼는지와 줄일 방법
  O->>O: 지출 변화 분해, 담당 선택 (시장 조사는 제외)
  par Adaptive: 동시 조사
    O->>SP: 지출 분석
  and
    O->>PR: 습관 분석
  end
  O->>SC: 앞 결과를 받아 대안 탐색
  O->>W: 검증한 결과
  W-->>U: 원인과 해결책
```

```mermaid
sequenceDiagram
  actor U as 고객
  participant O as Orchestrator
  participant PU as Purchase
  participant P as Product ×4
  U->>O: 늘 사는 것 전부 비교
  O->>PU: 구매 패턴
  par Parallel: 상품을 5개씩 분할
    O->>P: 묶음 1–4
  end
  O->>O: 같은 양 기준 가격과 월 절감액 계산, 대체 후보 검증
  O-->>U: 비교 결과 (요청 전에는 장바구니 유지)
```

### 1.8 Memory와 Context

```mermaid
flowchart TB
  SAY["고객 피드백"] --> CHK{"검증"}
  CHK --> MEM[("개인 기억")]
  MEM --> SEL["후보 선정"]
  MEM --> SUB["대체 상품 거르기"]
  MEM --> QTY["수량 조정"]
  SEL --> LIST["다음 장보기 목록"]
  SUB --> LIST
  QTY --> LIST
  LIST --> SAY
```

"이번 주엔 빼 줘"는 7일 제외, "앞으로 이 브랜드는 빼 줘"는 지속 제외, "양이 너무 많았어"는 수량 감소로 저장합니다. 긴 대화를 줄일 때도 고객이 직접 저장한 기준은 유지합니다.

### 1.9 Evaluation, Validation, Observability

```mermaid
flowchart TB
  M["Agent 제안"] --> S{"Schema 검증"}
  S --> T{"Tool / 상품 범위"}
  T --> B{"구매 조건과 숫자, 주장 검사"}
  B -->|"위반"| RE["제외, 재작성, 재계획"]
  B -->|"통과"| G{"고객이 담기를 요청했나"}
  G -->|"예"| OK["장바구니 반영"]
  G -->|"아니오"| SH["제안으로 표시"]
```

| 영역 | 구현 |
|---|---|
| Evaluation | 정책 Backtesting, Single/Multi 비교 실험, Routing 검증, Regression Test ([2장](#2-실험-및-검증-결과)) |
| Validation | 답의 숫자와 상품을 Tool 결과와 대조, 절약액, 합계는 코드 계산, 다른 종류, 속재료, 용도 상품은 대체에서 제외 |
| Observability | 관리자 콘솔의 Orchestration(배정 판단, Agent 구성, 위임 이유, 검증, 장바구니 동의), Execution Graph, Waterfall, Tool Calls, Token, 비용 |
| 고객 화면 | "어떻게 확인했는지"에 확인한 항목과 장바구니 변경 여부만 짧게 표시 |

### 1.10 책임 분담, 판단 정책, 실행 복구

모델 지시문에 의존하지 않고 코드에서 실행 범위를 통제합니다.

| 실행&nbsp;제어 | 구현 |
|---|---|
| Execution Budget | 기본 Worker 6회, Tool 30회, Worker당 90초, 실행당 240초, Token 600,000개, 추정 비용 $0.50 상한. 대량 비교와 전문 팀은 별도 상한 적용 |
| Trust Boundary | 권한 위반이 반복되면 제안 전용으로 신뢰 수준을 낮추고 Tool 호출 시마다 권한 확인 |
| Context 및 복구 | Context Budget으로 필수 선호와 제약을 보존하고, 성공한 Worker의 Checkpoint를 활용하여 제한적으로 재개 |
| Observability 및 Privacy | JSONL 실행 기록, 종료 상태(completed, partial, failed, needs_input), 종료 사유와 후속 행동 구분, 고객 입력의 민감 번호 형태 마스킹 |

- **코드:** 구매 간격, 단위 가격, 예산, 합계, Tool 권한, 실행 상한, 장바구니 변경
- **Agent:** 뜻 해석, 복합 조건, 필요한 정보 조회, 대체 상품 판단
- **고객:** 실제 재고 확인, 모호한 조건 확정, 최종 구매 결정

최근 6회 구매 간격의 중앙값과 구매량으로 재구매 시점을 추정합니다. 가격 상승만으로 담지 않고, 대체 용량에는 상한을 둡니다. 실행 상한과 반복 호출 차단, 제한된 Retry, 부분 결과, Checkpoint 재개, 가격 이벤트 큐(중복 방지), 관리자의 Tool 권한 회수와 작업 취소를 지원합니다.

## 2. 실험 및 검증 결과

| 평가&nbsp;항목 | 결과 |
|---|---|
| Regression Test (API 호출 없음) | **서버 360/360, 화면 16/16 통과** |
| Routing 검증 (실제 OpenAI 모델) | 실행 방식 배정 **13/14**, 요청하지 않은 장바구니 변경 **0건** |
| Single vs Multi-Agent 비교 (OpenAI) | 전문 작업 4유형 72회, 대량 비교 별도 18회 |
| Temporal Backtesting | 가상 100가구, 37,226개 구매 기록, 797개 평가 시점 |

### 2.1 추천 정책 비교와 제품 의사결정

과잉 추천으로 고객의 판단 부담을 늘리지 않기 위해 각 평가 시점까지의 구매 이력으로 이후 14일간 구매할 상품을 최대 5개 예측하는 6개 정책을 비교했습니다.

| 추천&nbsp;방식 | Precision(%) | Recall(%) | NDCG | 과잉추천(%) | 계절&nbsp;Recall(%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| A. 마지막 구매 및 전체 중앙 간격 | 57.4 | 40.6 | 0.484 | 0.4 | 43.3 |
| B. 최근 90일 구매 빈도 | 61.1 | **68.0** | **0.749** | 23.2 | 13.5 |
| C. 전체 기간 구매 빈도 | 58.0 | 64.8 | 0.716 | 17.1 | 5.8 |
| D. 현재 앱 (구매 주기, 수량, 중단 추정) | **65.6** | 34.9 | 0.460 | **0.0** | 40.4 |
| E. D + 전년도 동일 시기 | 62.1 | 35.6 | 0.465 | 1.2 | **90.4** |
| F. D + 유사 가구 추천 | 33.1 | 34.9 | 0.460 | 0.0 | 40.4 |

**설계 결정:** 불필요한 구매를 줄이기 위해 D를 기본 정책으로 채택하고 계절 상품은 별도 확인 대상으로, 유사 가구 정보는 탐색용으로 활용합니다.

평가 데이터는 Synthetic Dataset이며, 불필요 추천률은 Proxy Metric입니다.

### 2.2 Execution Strategy 비교 실험

**Research Question:** 복합 구매 판단에 전문 Agent의 협업이 실제로 필요한가, 아니면 하나의 Agent가 동일한 도구를 사용하는 편이 더 효율적인가? Agent 수 자체가 아니라 Task 특성에 따른 품질, 비용, 응답 시간의 Trade-off를 확인하여 Orchestrator의 배정 정책을 결정하는 것이 목적입니다. 배정 정책 수립을 위한 별도 비교 실험이며, 본 앱의 직접 측정 결과는 2.3에 정리했습니다. 실행 정책의 실험 근거는 OpenAI에 한정되며 Claude SDK는 기본 Runtime으로 지원합니다.

| 설계&nbsp;요소 | 실험&nbsp;조건 |
|---|---|
| Baseline / Treatment | Generalist Single vs Multi-Agent, 동일 질문을 양쪽에 실행 |
| Controlled Variables | 동일 모델 설정, Tool 및 데이터, 실행 상한, 필수 답변 항목, 대체 및 답변 규칙, Validation, 최대 1회 재작성 |
| Model Configuration | 분석/정리 Worker gpt-6.1-terra, Router gpt-6-luna로 설정 (모델 식별자는 실험 설정값) |
| Task Stratification | 전문 작업 4유형, 유형별 서로 다른 질문 3개 |
| Repeated Trials | 질문별 각 방식 3회: 4 × 3 × 2 × 3 = 72회 |
| Evaluation Rubric | 실행 전 질문, 필수 항목, 조건, 성공 기준과 정책 선택 기준 정의 |
| Blind Evaluation | 실행 방식 정보를 가린 상태에서 단일 평가자가 답변을 판정 |
| Metrics | Task Success, Task Completeness, 사실 및 제약 오류, 응답 시간 중앙값, 평균 API 비용 상한 추정 |

성공은 필수 항목과 제약을 모두 충족하고 사실 오류가 없는 경우입니다. 정책은 유형별 성공 횟수와 질문 간 일관성을 우선하고, 품질이 유사하면 시간과 비용의 Trade-off를 고려합니다. 절감 합계 전달 조건도 양쪽에서 동일하게 맞추고 영향을 받은 사례를 재실행했습니다. 표의 S/M은 Single/Multi 순서이며, 비용($)은 평균 USD 비용입니다.

| 질문&nbsp;유형 | 성공(S/M) | 완수율(%) | 중앙값(초) | 평균비용($) | 선택 |
| --- | --- | ---: | ---: | ---: | --- |
| 습관 + 영양 | **9/9** / 5/9 | 100 / 94 | **4.4** / 13.6 | 0.037 / 0.034 | Single |
| 절약 + 가족 | 3/9 / 3/9 | 67 / 67 | **7.0** / 14.6 | **0.035** / 0.089 | Single |
| 기사 + 습관 + 절약 | 8/9 / **9/9** | 97 / 100 | **5.8** / 12.3 | 0.037 / 0.049 | Single |
| 원인 분석 + 해결책 | 4/9 / **9/9** | 81 / 100 | 4.8 / 7.3 | 0.024 / 0.044 | **Multi (Adaptive)** |

**설계 결정:** 전문 영역이 복합적이라는 이유만으로 Multi-Agent를 사용하지 않습니다. 원인에 따라 후속 판단이 달라지는 작업에는 Adaptive Multi-Agent, 독립적인 대량 상품 비교에는 Parallel Multi-Agent, 나머지 복합 요청에는 Generalist Single Agent를 선택했습니다.

대량 비교 18회에서는 병렬화의 시간 단축을 관찰했으나 양쪽 모두 전체 성공 기준을 충족하지 못했습니다. 병렬 정책은 작업의 독립성을 고려한 설계 선택입니다.

[실험 질문 및 사전 판정 규칙](data/eval/policy-v2.json) (소규모 반복 실험, 단일 평가자).

### 2.3 Routing 검증

실험에서 정한 배정 정책이 실제로 적용되는지 확인하기 위해 Python 서버에서 OpenAI로 각 질문을 1회 실행했습니다. 기존 확인 질문 6개와, 마지막 수정 전에 고정한 새 질문 8개입니다.

| 질문&nbsp;유형 | N | 배정&nbsp;일치 | 중앙값(초) | 평균비용($) |
| --- | ---: | ---: | ---: | ---: |
| 대량 상품 비교 (Parallel) | 4 | 4/4 | 28.0 | 0.196 |
| 식비 원인 + 해결책 (Adaptive) | 2 | 2/2 | 11.6 | 0.071 |
| 절약+가족, 기사+절약, 그 밖의 복합 (Generalist Single) | 5 | 5/5 | 9.4 | 0.059 |
| 단일 전문 영역 (Single Specialist) | 1 | 1/1 | 8.1 | 0.041 |
| 장보기 준비, 구매 시점 질문 | 2 | 1/2 | 11.1 | 0.074 |
| **합계** | **14** | **13/14** |  |  |

동일 시스템의 JavaScript 구현에서는 Routing 14/14와 요청하지 않은 장바구니 변경 0건을 기록했습니다. Python 검증에서도 장바구니는 장보기 준비를 요청한 질문에서만 바뀌었습니다. 검증은 실행 방식 배정과 장바구니 동작을 대상으로 하며, 마지막 화면 검수 중 추가 수정 이전의 결과입니다.

질문 목록: [data/eval/routing-new-v2.json](data/eval/routing-new-v2.json), [data/eval/routing-new-v1.json](data/eval/routing-new-v1.json)

### 2.4 실행 방식별 응답 시간과 비용

동일 시스템의 JavaScript 구현에서 66개 요청을 실행한 참고 성능값입니다. Python 구현의 별도 Latency 실측값은 아닙니다.

| 실행&nbsp;방식 | 대표&nbsp;작업 | N | 중앙값(초) | P90(초) | 평균호출(회) | 평균비용($) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic Code | 가격/지출 조회, 목록 조작 | 32 | **&lt;0.1** | 1.4 | 0.1 | &lt;0.0001 |
| Workflow | 장보기, 예산 반영 | 12 | 12.7 | 18.0 | 4.9 | 0.0083 |
| Single Specialist | 영양, 남은 재료, 상황별 장보기 | 8 | 5.6 | 7.1 | 2.6 | 0.0024 |
| Generalist Single Agent | 가족 식단, 기사 기반 지출 판단 | 8 | 8.1 | 20.2 | 2.4 | 0.0082 |
| Parallel Multi-Agent | 대량 상품 비교 | 2 | 22.9 | 23.8 | 11.5 | 0.0312 |
| Adaptive Multi-Agent | 식비 원인 분석, 해결책 | 4 | 7.5 | 13.0 | 3.3 | 0.0025 |

**설계 효과:** 명확한 작업은 코드 중심으로 처리하고, 판단이 필요한 경우에만 Agent를 호출합니다.

## 3. 시장 분석 및 카테고리 선정 근거

### Personal AI Agent의 성장과 개인 데이터의 가치

Personal AI Agent는 일상적인 의사결정의 접점으로 성장하고 있습니다.

Personal AI Agent의 이용자와 이용 빈도가 증가할수록 구매 이력, 선호도, 이전 선택과 피드백 등 개인 데이터의 축적 속도도 빨라질 것으로 예상했습니다. **장기적인 경쟁력은 단순히 더 많은 요청을 처리하는 것이 아니라, 고객의 동의를 바탕으로 축적된 개인 데이터를 다음 의사결정에 활용하는 능력에서 비롯될 것이라고 판단했습니다.**

HistoryCart는 이러한 Data Flywheel의 가능성을 반복 구매가 빈번한 식료품 카테고리에서 검증하고자 합니다. 실제 구매 이력의 자동 연동에 앞서 가상 구매 이력과 명시적인 고객 선호를 기반으로 그 경험을 구현했습니다.

### 식료품 카테고리를 선택한 이유

네이버의 [2026년 8월 컬리N마트 공식 발표](https://www.navercorp.com/media/pressReleasesDetail?seq=10034619)에 따르면, 10회 이상 이용한 단골 고객의 72% 이상이 30–40대이며, 40대 고객은 평균 주 1회 이상 서비스를 방문했습니다. 반복 이용이 활발한 카테고리에서는 동일 고객의 구매 맥락을 재활용하는 제품이 지속적인 가치를 제공할 가능성이 있습니다.

| 선정&nbsp;기준 | 식료품의&nbsp;특성 |
|---|---|
| Frequency | 동일 상품의 반복 구매 빈도가 높음 |
| Personalization | 가구마다 구매 주기, 수량, 선호가 다름 |
| Temporality | 구매 시점, 계절 및 방문객 등 상황 변화가 중요함 |
| Decision Complexity | 가격, 용량, 예산, 가족 선호를 함께 고려해야 함 |
| Measurability | 목록 확정 시간, 추천 수정률, 구매 누락 등을 측정할 수 있음 |
| Retention | 반복 사용을 통해 개인 맥락과 피드백을 축적할 수 있음 |

## 4. 고객 및 Personal AI Agent 문제: 15 Pain Points

가정의 식료품 구매를 담당하는 35–50세 여성의 소비 행동을 분석하고, 기존 Personal AI Agent의 이용 사례와 UX 연구를 함께 검토했습니다. 쇼핑의 반복적인 판단 비용과 AI를 이용하는 과정에서 새로 발생하는 부담을 함께 줄이는 것을 목표로 했습니다.

### 식료품 구매 과정의 문제 (8가지)

초기 MVP는 반복적인 구매 의사결정 부담과 구매 조건 변화에 따른 상품 비교 부담을 핵심 문제로 선택했습니다. 이후 기존 제품의 방향을 유지하면서 식료품 구매 과정에서 발생하는 6가지 추가 문제로 분석 및 지원 범위를 확장했습니다. 이하 8가지 식료품 문제와 7가지 Personal AI Agent 이용 문제는 서로 연관되며, 각 문제를 독립적인 시장 규모로 합산하지 않습니다.

#### Pain Point 1. 반복적인 구매 의사결정 부담

고객은 자주 구매하는 식료품도 언제, 얼마나 샀는지 기억하고 필요한 상품을 다시 검색해야 합니다. [Cornell University의 연구](https://news.cornell.edu/stories/2023/10/online-grocery-baskets-less-varied-store-carts)는 4,388가구의 약 200만 건 장보기 기록에서 온라인 장보기의 연속 구매 간 중복 상품이 오프라인보다 두 배 이상 많고 상품 다양성이 약 10% 낮다는 점을 보여줍니다.

**제품 대응:** 구매 주기를 기반으로 필요한 상품을 장바구니에 미리 준비해, 빈 목록에서 반복적으로 시작하는 부담을 줄입니다. 반복적인 상품 탐색과 구매 기록 확인을 줄이는 것이 목표입니다.

**대표 시나리오:** 평소 14일마다 구매하는 김치를 마지막으로 구입한 지 15일이 지났다면 이번 장보기 후보로 제시하고, 구매한 지 얼마 되지 않은 두부는 보류합니다. 실제 재고는 고객이 확인합니다.

#### Pain Point 2. 가격 비교와 예산 관리의 부담

[국내 성인 여성의 전자상거래 식품 구매 연구](https://doi.org/10.4163/jnh.2019.52.3.310)는 인천 및 경기지역 성인 여성 410명을 조사했습니다. 그중 40대 온라인 식품 구매 경험자 109명의 주요 응답은 가격 및 품질 **46.8%**, 배송 및 운반 편의성 **27.5%**, 저렴한 가격 **26.6%**, 경제활동 및 육아에 따른 시간 부족 **25.7%**였습니다.

[이데일리의 소비자 인터뷰](https://m3.edaily.co.kr/News/Read?mediaCodeNo=257&newsId=01125046632365656)에서도 40대 워킹맘이 주말마다 할인 상품을 찾는 데 시간을 들여 20–30% 저렴한 상품을 구매하는 사례를 확인했습니다. [KISDI의 온라인 장보기 연구](https://www.kisdi.re.kr/bbs/view.do?bbsSn=114862&key=m2101113055776)에서는 온라인 장보기 이용자 중 35.6%가 이후 12주 동안 재이용하지 않았고, 온라인 가격이 저렴한 경우에도 구매의 약 80%가 오프라인에서 이루어졌습니다. 가격 정보 제공만으로 구매 편의성을 충분히 확보하기 어렵다는 문제에 주목했습니다.

추가로 [국내 수량할증 연구, 2020](https://www.kci.go.kr/kciportal/landing/article.kci?arti_id=ART002551224)는 대형 온/오프라인 매장 4곳의 상품 5,389개를 분석하여 **1,403개(26.0%)**에서 대용량 또는 묶음 상품의 단위 가격이 더 높은 사례를 확인했습니다. [영국 Competition and Markets Authority의 단위 가격 조사, 2024](https://www.gov.uk/government/publications/unit-pricing-analysis-and-consumer-research/summary-of-consumer-research-and-unit-pricing-analysis) 역시 할인 상품이나 대용량 포장이 항상 단위 가격 기준으로 저렴하지는 않음을 보여줍니다. 상품 단위 가격과 실제 지출을 함께 비교할 필요가 있습니다.

**제품 대응:** 구매 필요성, 단위 가격, 실제 결제액 및 가족의 선호를 함께 고려한 구매 대안을 제공합니다. 관측 가격과 구매 이력을 활용해 식비 변화의 원인을 가격, 수량, 구매 품목 변화로 구분합니다.

**대표 시나리오:** 평소 구매한 김치의 가상 구매가 대비 현재 관측 가격이 25% 높게 설정된 경우, 구매 필요성 및 대체 후보를 함께 검토합니다. 25%는 데모 설정값입니다.

#### Pain Point 3. HMR의 맛, 품질 및 개인 적합성에 대한 불확실성

가정간편식(Home Meal Replacement, HMR)은 조리 시간을 줄일 수 있지만, 새로운 상품의 맛과 품질이 가족의 선호에 맞을지 구매 전에 판단하기 어렵습니다. [Ji 외, Foods, 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC8949210/)는 국내 HMR 구매 경험자 306명의 응답을 분석했습니다. 새로운 메뉴와 맛의 다양성, 가격 대비 가치가 주요 개선 영역이었으며, 독특한 맛에 대한 만족도는 5점 만점에 2.71점이었습니다. 편의성만으로 구매 적합성을 충분히 설명할 수 없음을 보여주는 근거입니다.

**제품 대응:** 고객이 명시한 맛, 브랜드 및 구매 경험을 저장하고 Preference Analyst와 Shopping Scout가 다음 상품 탐색에 반영합니다. 구매 빈도 자체를 선호의 확정적 증거로 간주하지 않습니다.

**대표 시나리오:** "지난번 만두는 너무 짰어. 가족이 먹을 다른 만두를 찾아 줘." 명시한 구매 경험을 선호 조건으로 활용합니다.

#### Pain Point 4. 과다 구매와 식품 폐기

가구의 실제 소비량과 남은 식재료를 고려하지 않고 할인이나 대용량 상품을 구매하면 비용 절감이 식품 폐기로 이어질 수 있습니다. [Stefan 외, Food Quality and Preference, 2013](https://doi.org/10.1016/j.foodqual.2012.11.001)는 루마니아 소비자 244명의 설문에서 식사 계획과 장보기 습관이 자기보고 식품 폐기의 주요 예측 요인임을 확인했습니다. 국내 소비자 인터뷰에서도 필요한 양만 구매하기 위해 소량 식재료를 선택하는 사례가 나타납니다. [아시아경제, 2017](https://view.asiae.co.kr/article/2017041916071855846)은 해당 행동을 참고한 페르소나 자료입니다.

**제품 대응:** 최근 구매 이력으로 남아 있을 가능성이 있는 식재료를 추정하고, Meal Planner를 통해 남은 재료 활용과 부족한 상품 탐색을 지원합니다. 고객이 집에 있다고 명시한 재료는 구매 후보에서 제외합니다.

**대표 시나리오:** "집에 두부, 계란, 김치가 남아 있어. 이 재료를 활용하고 부족한 상품만 3만 원 안에서 준비해 줘."

#### Pain Point 5. 가족별 선호와 조건의 충돌

가족이 함께 먹는 식품은 가격뿐 아니라 맛, 식사량, 연령 및 개인별 선호를 고려해야 합니다. [Fulkerson 외, Journal of the American Dietetic Association, 2008](https://pubmed.ncbi.nlm.nih.gov/18375230/)는 8–10세 자녀를 둔 부모 107명의 편의표본 조사에서 40.2%가 적어도 일부 날에 음식 관련 갈등을 경험했다고 보고했습니다. 식사 계획과 자녀의 편식에 대한 도움을 원하는 응답도 확인했습니다. 국내 사례로는 [연합뉴스, 2025](https://www.yna.co.kr/view/AKR20251206026000030)의 치즈와 버터 가격 상승에 대응하는 40대 주부 인터뷰를 참고했습니다.

**제품 대응:** Family Coordinator가 고객이 전달한 가족 구성원의 상충하는 조건을 분석하고, 필요한 경우 Meal Planner, Nutrition Analyst, Shopping Scout와 협업하여 상품 후보를 탐색합니다. 가족 구성원별 선호는 명시된 정보와 저장된 맥락을 사용하며 임의로 추론하지 않습니다.

**대표 시나리오:** "아이는 매운 음식을 못 먹고 남편은 매운 음식을 좋아해. 가족이 함께 먹을 저녁을 3만 원 안에서 준비해 줘."

#### Pain Point 6. 식품 성분 및 영양정보 비교의 어려움

고객이 당류, 나트륨, 단백질 등을 고려해 상품을 비교하려면 개별 상품의 영양표시와 기준 용량을 확인해야 합니다. [이금옥, 조우균, 한국식생활문화학회지, 2023](https://db.koreascholar.com/Article/Detail/429022)은 경기도 시흥지역 주부 294명의 설문에서 연령에 따른 영양표시 인지, 이해 및 이용 차이를 확인했습니다.

**제품 대응:** Nutrition Analyst가 공개 식품 데이터의 영양 참고값을 조회하고 상품 후보 탐색에 활용합니다. 정확한 개별 상품 성분표와 연결되지 않은 값은 참고정보로 구분하며, 확인할 수 없는 당류와 나트륨 등은 명시합니다.

**대표 시나리오:** "평소 구매하던 간편식 중 나트륨이 적고 단백질이 풍부한 대안을 찾아 줘."

#### Pain Point 7. 신선식품 품질에 대한 불확실성

온라인에서는 농산물의 신선도, 숙성도, 상태를 직접 확인하기 어렵습니다. [Kühn 외, Journal of Business Research, 2020](https://doi.org/10.1016/j.jbusres.2020.05.017)은 온라인 신선식품 구매 상황에서 촉각 정보를 중시하는 소비자가 품질에 대해 더 큰 우려를 나타낸다는 연구 결과를 제시했습니다. [농촌진흥청의 도시 소비자 600명 조사, 2022](https://www.rda.go.kr/board/board.do?dataNo=100000778083&mode=view&prgId=day_farmprmninfoEntry)도 온라인 신선 농산물의 신선도, 안전성, 맛 및 정확한 정보 제공의 중요성을 다룹니다.

**제품 대응 (확장 방향):** 현재 계절별 구매 이력과 저장된 시장 정보를 활용합니다. 향후 산지, 수확일, 품질 정보, 신뢰할 수 있는 구매 후기 및 판매처 정보 확보를 통해 비교 가능성을 검토할 계획입니다.

**대표 시나리오:** "이번 주에 살 과일 중 제철이고 상태가 좋은 상품을 찾아 줘."

#### Pain Point 8. 재구매 시점 및 대체 상품 판단의 어려움

재구매 주기가 도래했더라도 가격, 품절 및 가족 선호 변화에 따라 기존 상품을 유지하거나 대체할지 결정해야 합니다. [Hoang 및 Breugelmans, Journal of Retailing, 2023](https://doi.org/10.1016/j.jretai.2022.06.006)은 3,000가구 이상이 참여한 두 차례의 모의 구매 실험에서 과거 구매 이력과 상품군의 주요 속성을 고려한 대체 정책이 품절 시 대체 상품 수용에 긍정적인 영향을 미침을 확인했습니다. 상품군에 따라 맛 또는 브랜드의 중요성이 달라질 수 있습니다.

**제품 대응:** 개인별 구매 간격, 수량, 관측 가격, 명시된 선호 및 대체 후보를 바탕으로 재구매와 보류 여부를 판단합니다. 대체 후보의 종류, 용도, 용량 및 가격을 검토하고 실제 구매 결정은 고객에게 유지합니다. 과거 구매 및 가격 정보만으로 현재 가정 내 재고나 실시간 품절 여부를 확정하지 않습니다.

**대표 시나리오:** "평소 사던 상품의 가격이 올랐어. 아이가 먹는 브랜드는 유지하고 나머지만 더 저렴한 상품으로 바꿔 줘."

### Personal AI Agent 이용 과정의 문제 (7가지)

#### Pain Point 9. 자연어 중심 인터페이스의 입력 부담

[Nielsen Norman Group의 연구](https://www.nngroup.com/articles/less-chat-more-answer/)에서 참가자 9명이 AI 챗봇 8개를 사용한 결과, 적은 입력으로 원하는 결과를 얻는 방식을 선호했습니다. [Jakob Nielsen](https://jakobnielsenphd.substack.com/p/prompt-driven-ai-ux-hurts-usability)은 요구사항을 자연어로 구체화하는 부담(Articulation Barrier)을 지적했으며, [Prompt Controls 연구](https://www.nngroup.com/articles/prompt-controls-genai/)는 입력 부담을 줄이는 인터페이스를 제안합니다.

**복합 조건은 자연어로 전달하고, 상품 선택, 수량 변경, 선호 수정 등 단순 조작은 UI에서 직접 수행하도록 했습니다.**

#### Pain Point 10. 텍스트 중심 답변의 낮은 정보 전달 효율

여러 상품의 가격, 용량, 수량 및 추천 이유가 긴 문장에 섞이면 고객은 필요한 정보를 다시 찾아야 합니다. 위 NN/g 연구에서도 답변을 빠르게 훑어볼 수 있는 형식에 대한 선호가 나타났습니다.

**긴 답변을 최소화하고 상품 이미지, 가격 비교, 구매 주기 Progress Bar 및 직접 조작 UI로 결과를 시각화했습니다.**

#### Pain Point 11. 개인 맥락을 반복해서 설명하는 부담

구매 이력과 가족 구성, 예산, 브랜드 선호 같은 정보가 다음 의사결정에 반영되지 않으면 고객은 같은 조건을 반복해서 전달해야 합니다. 이는 반복 구매에서 특히 중요한 제품 가설입니다. Fortune이 인용한 Vogue Business 조사에서도 AI가 개인의 스타일을 일관되게 이해한다고 평가한 응답은 2%였습니다. [Fortune, Meta Muse 사례](https://fortune.com/2026/09/11/meta-muse-ai-shopping-agent-consumer-trust/)

**12가지 개인화 기준과 구매 피드백을 지속적으로 활용하며, 저장된 맥락을 고객이 직접 확인하고 수정할 수 있도록 설계했습니다.**

#### Pain Point 12. 원하지 않는 선제적 추천

[TechCrunch의 Instinct 사례(2026-09-30)](https://techcrunch.com/2026/09/30/instincts-new-product-recommendations-are-giving-some-users-the-ick/)에서는 이메일과 여행 일정 등을 활용한 상품 추천에 일부 사용자가 불쾌감을 표현하거나 사전 확인을 요구했습니다. 먼저 행동하는 Agent일수록 고객의 의도와 행동 범위를 구분하는 것이 중요합니다.

**고객이 접속한 화면에서 구매 이력을 바탕으로 장보기 목록을 준비합니다. 원하지 않는 알림을 보내거나 가격 상승만으로 구매를 유도하지 않습니다.**

#### Pain Point 13. AI의 자율 실행과 자동 결제에 대한 불안

[Fortune이 인용한 Vogue Business 조사(2026-09-11)](https://fortune.com/2026/09/11/meta-muse-ai-shopping-agent-consumer-trust/)에서는 72%가 AI에 카드 정보를 제공하지 않겠다고 답했고, 취향을 이해하더라도 쇼핑을 위임하겠다는 응답은 31%였습니다. [Forrester의 조사(2026-06-15)](https://www.forrester.com/blogs/consumers-arent-ready-to-delegate-payments-to-ai-agents/)에서도 결제 한도를 설정하더라도 약 4분의 3이 AI에 결제를 맡기는 데 불편함을 느꼈습니다.

**Agent의 역할을 구매 판단과 목록 준비에 집중시키고, 주문 및 결제와 최종 구매 결정은 고객에게 유지합니다.**

#### Pain Point 14. 실행 결과의 신뢰성

[전자신문의 피클 이용 사례](https://m.etnews.com/20261127000004)에서는 샴푸 주문은 완료됐으나 주문번호가 잘못 안내됐습니다. 자연스러운 답변뿐 아니라 실제로 요청한 작업이 정확히 반영됐는지가 중요합니다.

**복합 요청을 분리해 처리하고, 상품 ID, 가격, 수량, 예산, 제외 조건 및 Tool Permission을 코드 수준에서 검증합니다.**

#### Pain Point 15. 불필요한 모델 호출과 응답 지연

단순한 가격 조회나 장바구니 수정도 LLM을 거치면 고객이 기다려야 하는 시간과 운영 비용이 증가할 수 있습니다. 이를 구현 과정에서 함께 해결할 Engineering Challenge로 설정했습니다.

**정형화된 작업은 Deterministic Fast Path로 처리하고, 복합적인 판단에 Agent를 사용합니다.** 모델이 필요 없는 조회와 목록 수정은 코드가 바로 답합니다.

위 연구와 이용 사례는 제품 설계의 근거이며 개별 사례를 경쟁 서비스 전체의 성능으로 일반화하지 않습니다. [피클](https://apps.apple.com/kr/app/%ED%94%BC%ED%81%B4-%EB%82%98%EB%A7%8C%EC%9D%98-ai-%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8/id6795790129?platform=iphone&see-all=reviews) 역시 쇼핑 기능을 제공하고 있습니다.

### Pain Point 요약

| # | 분류 | Pain&nbsp;Point | 고객&nbsp;문제 | 제품&nbsp;대응 |
|---:|---|---|---|---|
| 1 | 식료품 | 반복 구매 | 같은 상품도 구매 시점과 수량을 매번 기억하고 검색해야 함 | 구매 주기 기반 목록 사전 준비 |
| 2 | 식료품 | 가격 및 예산 | 가격, 용량, 할인 조건을 비교해 예산을 맞추기 어려움 | 단위 가격, 결제액 및 식비 변화 분석 |
| 3 | 식료품 | HMR 적합성 | 간편식의 맛과 품질이 가족 취향에 맞을지 알기 어려움 | 구매 경험과 선호를 반영한 대안 탐색 |
| 4 | 식료품 | 과다 구매 및 폐기 | 남은 재료를 고려하지 않으면 중복 구매와 식품 폐기 발생 | 남은 재료 추정, 식단 제안 및 보유 재료 제외 |
| 5 | 식료품 | 가족 선호 충돌 | 가족마다 다른 맛, 식사량, 선호를 동시에 고려해야 함 | 가족 조건에 맞는 상품 및 식단 탐색 |
| 6 | 식료품 | 영양정보 비교 | 상품마다 다른 영양표시와 기준 용량을 비교하기 어려움 | 공개 영양 참고값 비교 및 미확인 정보 표시 |
| 7 | 식료품 | 신선식품 품질 | 온라인에서 신선도와 숙성도를 직접 확인하기 어려움 | 계절 및 시장 정보 활용, 품질 데이터는 향후 확보 |
| 8 | 식료품 | 재구매 및 대체 판단 | 구매 주기가 도래해도 가격과 선호에 따라 대체 여부를 판단해야 함 | 구매 필요성, 가격 및 대체 후보 검토 |
| 9 | Personal AI Agent | 자연어 입력 부담 | 단순 조작도 매번 문장으로 요청해야 함 | 상품 선택, 수량 및 선호 수정 UI |
| 10 | Personal AI Agent | 텍스트 중심 답변 | 긴 답변에서 상품별 가격과 추천 근거를 찾기 어려움 | 상품 카드, 가격 비교 및 구매 주기 시각화 |
| 11 | Personal AI Agent | 맥락 반복 설명 | 예산, 가족 구성, 선호를 매번 다시 알려야 함 | 개인화 기준 및 구매 피드백 저장과 재사용 |
| 12 | Personal AI Agent | 원치 않는 선제 추천 | 요청하지 않은 알림이나 상품 추천이 부담스러움 | 접속 시 목록 준비, 불필요한 알림 및 구매 유도 제한 |
| 13 | Personal AI Agent | 자율 실행 및 결제 불안 | AI가 동의 없이 주문하거나 결제할까 걱정됨 | 구매 판단과 목록 준비만 지원, 최종 결정은 고객 |
| 14 | Personal AI Agent | 실행 신뢰성 | 그럴듯한 답변과 실제 처리 결과가 다를 수 있음 | 복합 요청 분리, 상품 및 조건 검증 |
| 15 | Personal AI Agent | 응답 지연 | 단순 요청에도 모델을 호출하면 대기 시간과 비용이 증가함 | Deterministic Fast Path, 필요한 경우만 Agent 호출 |

### Pain Point의 잠재적 경제 규모

주 1회 장보기, 회당 의사결정 20–30분, 시간당 기회비용 15,000원, 월 식료품 지출 50만 원을 가정했습니다.

| 항목 | 연간&nbsp;추정치 |
| --- | --- |
| 구매 의사결정 시간 | 17.3–26시간 |
| 시간의 기회비용 | 26만–39만 원 |
| 과지불 및 불필요한 구매 (지출의 3–5% 가정) | 18만–30만 원 |
| **총 잠재적 경제 부담** | **44만–69만 원** |

목록 확정 시간을 30% 줄이고 식료품 지출의 3–5%에 해당하는 과지불과 불필요한 구매를 줄인다는 가정에서는 연간 약 25.8만–41.7만 원의 잠재적 고객 가치를 기대할 수 있습니다. 이는 실제 측정 성과가 아니라 검증할 시나리오이며, 시간의 기회비용은 현금 절감액과 구분합니다.

## 5. 타깃 고객 및 페르소나

핵심 타깃은 가정의 식료품 구매를 주로 담당하는 한국의 35–50세 여성입니다. 반복 구매의 필요성과 가격 부담, 가족 구성원의 선호, 시간 제약이 서로 충돌하는 상황에 집중했습니다. 공개 소비자 인터뷰에서 확인한 행동을 기반으로 구매 성향이 다른 5명의 Synthetic Persona를 구성했습니다.

**5명의 페르소나는 서로 다른 구매 행동과 의사결정 문제를 대표합니다.** 정미경(43세, 자녀 2명)은 가족 선호와 예산 제약이 함께 작용하는 사례로, [연합뉴스의 2025년 인터뷰](https://www.yna.co.kr/view/AKR20251206026000030)를 참고한 기본 데모 고객입니다.

| 페르소나 | 행동&nbsp;특성 | 구매(회) | 상품(종) | 기사&nbsp;근거 |
| --- | --- | ---: | ---: | --- |
| 정미경 (43세) | 반복 구매, 가족 선호, 가격 상승 대응 | 697 | 19 | [연합뉴스, 2025](https://www.yna.co.kr/view/AKR20251206026000030) |
| 한수진 (46세) | 주말 장보기, 할인 및 대체 상품 탐색 | 469 | 19 | [이데일리, 2022](https://m3.edaily.co.kr/News/Read?mediaCodeNo=257&newsId=01125046632365656) |
| 최혜원 (39세) | 직장 병행, 시간 절약 | 734 | 18 | [아시아경제, 2017](https://view.asiae.co.kr/article/2017041916071855846) |
| 박은영 (45세) | 가격, 용량, 구매처 비교 | 354 | 17 | [연합뉴스, 2022](https://www.yna.co.kr/view/AKR20221109170300003) |
| 윤서영 (44세) | 소량 반복 구매, 과잉 구매 방지 | 860 | 18 | [아시아경제, 2018](https://view.asiae.co.kr/article/2018041809590939706) |

5명의 24개월간 상품별 누적 구매 횟수는 총 3,114회이며, 전체 고유 구매 상품은 79종입니다. 이름, 세부 연령, 가족 구성, 예산, 구매 이력은 시연을 위해 가상으로 설정했습니다. 상품별 누적 구매 횟수는 주문 횟수나 총 구매 수량이 아닙니다.

### 페르소나별 재구매 판단표

관리자 화면과 같은 표입니다. 가상 이력 24개월에서 누적 구매가 많은 5개 상품을 정리했습니다. **이전 가상 구매가 대비**는 지난 결제 가격과 현재 가격의 차이이며 참고용입니다. 가격 상승만으로는 목록에 담지 않습니다. 표의 횟수는 누적 구매 횟수(회), 간격은 구매 주기(일), 경과는 마지막 구매 후 경과일, 잔여는 다음 재구매까지 남은 일수(음수는 초과), 변동률은 가격 변동(%)입니다.

#### 정미경 (반복 구매 및 가격 부담형)

- 기사 속 행동: 40대 주부가 아이들이 많이 먹는 치즈, 버터를 늘 사 왔는데, 가격이 올라 아껴 먹으라고 말하게 됐다.
- 직접 정한 가정: 이름, 세부 연령(43), 자녀 둘, 예산, 브랜드 선호, 구매 품목
- 앱에서 푸는 문제: 반복 구매 패턴 분석, 가격 상승 감지, 대체 상품 추천

| 상품 | 횟수 | 간격 | 경과 | 잔여 | 판단 | 변동률 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 | 4 | 6 | 구매 보류 | +0.1 |
| 비비고 포기배추김치 900g | 52 | 14 | 15 | -1 | 구매 권장 | +25.0 |
| 고메 크리스피너겟 450g | 52 | 14 | 11 | 3 | 구매 주기 임박 | +13.6 |
| CJ 꼬마 돈까스 400g | 52 | 14 | 9 | 5 | 구매 주기 임박 | +11.2 |
| 비비고 두부듬뿍 된장찌개 460g | 52 | 14 | 6 | 8 | 구매 보류 | -0.1 |

계절성 표시 상품: 농심 신라면 120g 20봉, 백설 찹쌀 호떡믹스 400g


#### 한수진 (반복 장보기 및 할인 탐색형)

- 기사 속 행동: 40대 워킹맘이 주말마다 장을 보며 할인 상품을 찾는 데 시간을 많이 쓰고, 흠집 상품이나 유통기한 임박 상품을 20–30% 싸게 산다.
- 직접 정한 가정: 이름, 세부 연령(46), 가족 구성, 예산, 브랜드 선호, 구매 품목
- 앱에서 푸는 문제: 정기 장보기 준비, 가격 변화에 따른 추천

| 상품 | 횟수 | 간격 | 경과 | 잔여 | 판단 | 변동률 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 비비고 수제 진한 고기만두 327g | 104 | 7 | 7 | 0 | 구매 권장 | +16.4 |
| 해찬들 물로만 끓여도 깊고진한 차돌 된장찌개 양념 450g | 52 | 14 | 13 | 1 | 구매 권장 | +0.0 |
| 미정당 어묵떡볶이 346g(용기형) | 52 | 14 | 6 | 8 | 구매 보류 | +0.1 |
| CJ 경양식 돈까스 340g | 35 | 21 | 8 | 13 | 구매 보류 | +11.1 |
| 비비고 썰은배추김치 1.8kg | 26 | 28 | 27 | 1 | 구매 권장 | +21.9 |

계절성 표시 상품: 미정당 국산쌀 떡국떡 1kg


#### 최혜원 (시간 부족형)

- 기사 속 행동: 39세 워킹맘이 마트에 직접 가기 힘들어 업무 중 온라인몰에서 고기, 채소, 과일을 주문하고, 시간 절약 면에서 만족한다.
- 직접 정한 가정: 이름, 가족 구성, 예산, 간편식 선호, 구매 품목(연령은 기사와 같음)
- 앱에서 푸는 문제: 구매 이력 기반 장보기 사전 준비, 상품 탐색 부담 감소

| 상품 | 횟수 | 간격 | 경과 | 잔여 | 판단 | 변동률 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 햇반컵반 불닭마요덮밥 219g | 73 | 10 | 5 | 5 | 구매 주기 임박 | +0.1 |
| 비비고 윤주모 셰프 황태국 200g | 72 | 10 | 11 | -1 | 구매 권장 | +0.1 |
| 햇반 스팸김치 볶음밥 220g(용기형) | 61 | 12 | 7 | 5 | 구매 주기 임박 | +0.1 |
| CJ 가쓰오우동 933.2g(4인분) | 52 | 14 | 13 | 1 | 구매 권장 | +15.0 |
| 햇반컵반 스팸마요덮밥 219g | 52 | 14 | 12 | 2 | 구매 권장 | +0.1 |

계절성 표시 상품: 햇반 동지팥죽 420g


#### 박은영 (가격 및 구매처 비교형)

- 기사 속 행동: 40대 초반 소비자가 비싸다고 느껴 대파를 담았다가 빼고, 마늘은 재래시장이 같은 값에 더 많이 준다고 비교했다.
- 직접 정한 가정: 이름, 성별, 세부 연령(45, 기사의 '40대 초반'과 다름), 가족 구성, 예산, 구매 품목
- 앱에서 푸는 문제: 단위 가격 정규화, 용량 비교

| 상품 | 횟수 | 간격 | 경과 | 잔여 | 판단 | 변동률 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 더건강한 저당 닭가슴살 데리야끼맛 120g | 104 | 7 | 8 | -1 | 구매 권장 | +19.1 |
| 매일우유 저지방 1% 200ml 24팩 | 35 | 21 | 10 | 11 | 구매 보류 | +0.0 |
| 크레잇 실속 물만두 1kg | 34 | 21 | 19 | 2 | 구매 권장 | +0.0 |
| 크레잇 생활반찬 넓적 너비아니 1.5kg | 26 | 28 | 15 | 13 | 구매 주기 임박 | +11.1 |
| 더건강한 닭가슴살 통살페퍼800g | 24 | 30 | 28 | 2 | 구매 권장 | +0.0 |

계절성 표시 상품: 삼호 부산어묵 골드사각 200g


#### 윤서영 (소량 및 반복 구매형)

- 기사 속 행동: 44세 주부가 식사 준비 중 모자란 식재료를 자주 발견하고, 마트의 번거로움과 과다 구매를 피해 편의점에서 소포장 식품을 산다.
- 직접 정한 가정: 이름, 가족 구성, 예산, 브랜드 선호, 구매 품목(연령은 기사와 같음)
- 앱에서 푸는 문제: 재구매 시점 추정, 적정 용량 추천, 불필요한 구매 방지

| 상품 | 횟수 | 간격 | 경과 | 잔여 | 판단 | 변동률 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 더건강한 닭가슴살 소시지 청양고추 80g | 104 | 7 | 8 | -1 | 구매 권장 | +17.6 |
| 행복한콩 국산콩 순두부 330g | 104 | 7 | 4 | 3 | 구매 주기 임박 | -0.1 |
| 행복한콩 국산콩100% 두부 찌개용 180g | 73 | 10 | 8 | 2 | 구매 권장 | +0.1 |
| 행복한콩 국산콩100% 두부 부침용 180g | 73 | 10 | 6 | 4 | 구매 주기 임박 | +0.1 |
| 맥스봉 빅소시지 150g | 73 | 10 | 4 | 6 | 구매 보류 | -0.2 |

계절성 표시 상품: 칸쵸 단팥 호빵 372g, 4입 4개


[페르소나별 구매 패턴 및 개인화 기준 보기](http://localhost:8787/admin#users)

## 6. 제품 설계 및 차별점

### 장보기의 출발점 자체를 바꾸는 Proactive Decision Support

기존 쇼핑에서는 고객이 빈 장바구니에서 필요한 상품을 떠올리고 검색합니다. 대화형 Agent 역시 고객의 첫 요청에서 시작하는 방식이라면 반복적인 입력 부담이 남습니다.

**HistoryCart는 구매 주기가 도래했거나 임박한 상품을 장바구니에 미리 담아 둡니다. 반복적인 구매 판단이 이미 처리된 상태에서 고객은 목록을 검토하고, 이번에 달라진 예산이나 가족 상황에 맞춰 추가적인 지원을 받을 수 있습니다.**

| 구매&nbsp;의사결정 | 기존&nbsp;구매&nbsp;방식 | HistoryCart |
|---|---|---|
| 무엇을, 언제 구매할까? | 필요한 상품과 지난 구매일을 기억 | 구매 주기와 계절 패턴 기반 후보 준비 |
| 얼마나 구매할까? | 평소 구매량과 현재 상황을 다시 판단 | 구매량, 가족 구성 및 방문객 조건 반영 |
| 어떤 상품을 구매할까? | 가격과 용량을 직접 비교 | 단위 가격과 실제 결제액을 함께 비교 |
| 구매를 미뤄도 될까? | 구매 필요성을 직접 판단 | 최근 구매 이력을 바탕으로 보류 제안 |
| 다음에는 어떻게 구매할까? | 이전 선택과 경험을 다시 설명 | 명시적인 선호와 피드백을 다음 판단에 반영 |

### 고객의 자연어 부담을 최소화하는 Visual-first UX

**고객의 자연어 입력 부담을 최소화하고, 긴 답변 대신 상품 중심의 시각화와 직접 조작 UI를 제공합니다. 자연어 대화는 복합적인 조건을 전달할 때 사용하되, 단순한 조작까지 고객이 문장으로 설명할 필요는 없도록 했습니다.** Conversational UI와 Direct Manipulation UI를 결합해 결과 확인부터 수정까지 이어지도록 설계했습니다.

### MVP 정의

**핵심 가설:** 구매 이력과 개인 선호를 활용해 필요한 상품, 구매 시점, 수량 및 대안을 미리 준비하면 고객의 반복적인 구매 의사결정 부담을 줄일 수 있습니다.

MVP는 이 가설을 검증하기 위해 구매 판단과 장보기 목록 준비에 집중하며, 실제 구매 실행은 범위에서 제외했습니다.

| MVP&nbsp;포함&nbsp;범위 | MVP&nbsp;제외&nbsp;범위 |
|---|---|
| 구매 주기 및 수량 분석, 장보기 목록 사전 준비 | 실제 주문 및 결제 |
| 상품 검색, 단위 가격 및 대체 상품 비교 | 여러 쇼핑몰의 실시간 가격 비교 및 가격 감시 알림 |
| 자연어 기반 예산, 가족 구성 및 구매 조건 반영 | 실제 가정 내 재고 확인 |
| 구매 경험과 개인 선호 저장 및 수정 | 외부 구매 이력 자동 연동 |
| 계절별 구매 패턴과 수집된 시장 정보 활용 | 상품 리뷰 및 성분 분석 |

영양 정보는 외부 데이터의 참고값을 제공하며, Google Calendar는 일정 작성 화면을 여는 링크로 지원합니다.

#### MVP 이후 식료품 문제 해결 범위 확장

초기 MVP의 반복 구매 판단과 가격/대체 비교 기능은 유지하면서, 식비 원인 분석, 구매 습관 변화, 상황별 상품 탐색, 가족별 선호 조율, 남은 재료 활용 및 영양 참고정보 조회를 지원하도록 확장했습니다. 실행 방식은 질문 유형별 비교 실험에 따라 선택합니다. 상세 구현은 [1장](#1-ai-agent-및-orchestration-설계), 평가와 한계는 [2장](#2-실험-및-검증-결과)을 참조합니다.

### 고객 가치

| 가치 | 설계&nbsp;방향 |
|---|---|
| 시간 | 반복 검색, 구매 기록 확인 및 비교 과정 감소 |
| 스트레스 | 고객이 직접 판단해야 하는 조건과 선택지 감소 |
| 금전 | 과지불, 불필요한 구매 및 부적절한 대용량 구매 방지 |
| 신뢰 | 추천 근거와 불확실성 제공, 최종 선택권 유지 |
| 지속적인 개인화 | 사용 과정에서 축적된 구매 맥락과 피드백을 다음 장보기에 활용 |

**HistoryCart의 핵심은 고객에게 더 많은 선택지를 보여주는 것이 아니라, 기존 구매 맥락을 활용해 반복적인 의사결정을 사전에 처리하고 이번에 필요한 결정만 남기는 것입니다.**

## 7. 핵심 기능 및 66가지 장보기 아이디어

| 핵심&nbsp;기능 | 구현&nbsp;내용 |
|---|---|
| Proactive Preparation | 접속 시 재구매 후보로 장보기 목록을 준비 (초기 목록은 LLM 호출 없이 계산) |
| Context-aware Shopping | 예산, 가족 수, 방문객, 계절 및 복합 조건 반영 |
| Price Intelligence | 현재 관측 가격, 이전 구매가, 단위 가격, 실제 결제액 및 대체 상품 비교 |
| Progressive Personalization | 12가지 개인 기준 관리, 일시적 요청과 장기 선호 구분, 구매 피드백 반영 |
| Purchase Timing | 개인별 구매 주기 추정, 불필요한 구매 보류, 계절 상품 확인 |
| Visual-first UX | 사진 카드, 구매 주기 시각화, 가격 비교 및 직접 조작 |
| Purchase Analytics | 월별 지출, 구매 빈도, 과거 구매 기록 및 계절별 패턴 조회 |

### Idea Tab: 9개 분야, 66가지 요청

고객이 무엇을 물어볼지 고민하지 않도록 **Prompt Discovery**를 지원합니다. 상품명이나 금액 등 필요한 값만 입력하면 됩니다.

| 분야 | 요청&nbsp;수 | 요청&nbsp;목록 |
|---|---:|---|
| 장보기 준비 | 12 | 이번 주 장보기 챙기기, 평소 먹던 것 담기, 곧 떨어질 것 보기, 이 상품 언제 떨어질까, 계절 상품 챙기기, 살 만한 것 추천받기, 구글 캘린더에 장보기 넣기, 영양 정보 보기, 손님 오는 주 준비, 아이들 먹을 것 위주, 캠핑 먹거리 챙기기, 아이 도시락 준비 |
| 목록 관리 | 6 | 상품 담기, 원하는 개수로 담기, 상품 빼기, 담긴 목록 보기, 지금 총액 보기, 장보기 마무리 |
| 예산과 절약 | 11 | 금액 안에서 장보기, 예산 정해 두기, 식비 줄이기, 10% 줄여서 준비, 더 싼 상품 찾기, 이 상품보다 싼 것, 대용량 빼고 담기, 오른 값이 부담될 때, 미리 사둘지 판단, 월간 절감 계획, 식비 아낄 곳 찾기 |
| 가격 비교 | 5 | 비싸진 상품 보기, 이 상품 지금 얼마, 이 상품 비교하기, 이런 상품 뭐 있어, 자주 사는 것 전부 비교 |
| 구매 기록 | 11 | 얼마 썼는지 보기, 이번 달 지출, 자주 산 상품 순위, 올해 많이 산 것, 작년 이맘때 산 것, 작년 이맘때 몇 번 샀지, 최근에 몇 번 샀지, 얼마나 자주 사지, 마지막으로 언제 샀지, 지난 분기와 비교, 늘어난 구매 찾기 |
| 개인 선호 | 9 | 이번 주만 빼기, 브랜드 계속 빼기, 브랜드 유지하기, 아이 것은 브랜드 유지, 양이 많았을 때, 큰 용량 좋아함, 담긴 대로 두기, 왜 담았는지 듣기, 요즘 취향 변화 |
| 시장, 식비 분석 | 4 | 물가 기사 영향 보기, 식비 변화 이유, 오른 품목 대안, 이번 달 조심할 품목 |
| 가족 선호, 식단 | 4 | 입맛 다른 가족 식단, 아이 간식 고르기, 주말 가족 저녁, 일주일 저녁 식단 |
| 식재료, 영양 | 4 | 남은 재료 활용, 집에 있을 재료, 음식 영양 비교, 덜 짠 음식 고르기 |
| **합계** | **66** | |

MVP는 구매 판단과 목록 준비에 집중합니다. 실제 주문 및 결제, 외부 구매 이력 자동 연동, 실시간 가격 감시 및 가정 내 재고 확인은 후속 확장 범위입니다. 영양 정보는 외부 데이터의 참고값이며 Google Calendar는 일정 작성 링크를 제공합니다.

## 8. 대표 서비스 시나리오

기본 데모 고객인 정미경으로 접속하면 개인 구매 패턴을 바탕으로 상품별 구매 시점과 가격을 확인할 수 있습니다.

| 상품 | 구매&nbsp;이력 | 구매&nbsp;판단 |
| --- | --- | --- |
| 비비고 포기배추김치 900g | 52회 구매, 평소 14일 간격, 마지막 구매 15일 전 | 재구매 후보, 이전 가상 구매가 대비 +25%로 대안 비교 |
| 행복한콩 두부 부침용 180g | 73회 구매, 평소 10일 간격, 마지막 구매 4일 전 | 구매 보류 |
| 고메 크리스피너겟 450g | 52회 구매, 평소 14일 간격, 마지막 구매 11일 전 | 구매 주기 임박 |
| 백설 찹쌀 호떡믹스 400g | 이전 겨울의 구매 이력 | 계절 상품으로 별도 확인 |

### 실제 실행한 대표 대화 예시

| 사용자&nbsp;요청 | 실행&nbsp;결과 |
|---|---|
| 이번 주 김은 빼고 3만 원 안에서 준비해 줘 | 김 종류를 이번 주만 제외하고 24,111원 목록을 구성. 보류 상품과 수량 조정 대안 제시 |
| 김치 빼고, 라면 비교해 줘, 아이 간식 추천해 줘 | 제외, 가격 비교, 추천을 개별 작업으로 분리하고 상품별 결과 제공 |
| 주말에 손님 어른 2명, 아이 1명 와 | 평소 식사 인원이 불명확하면 확인한 뒤 기억하고 수량 조정에 활용 |
| 평소보다 20% 줄여서 장보기 준비해 줘 | 절감 기준이 모호하면 기존 예산과 평소 구매액 중 선택하도록 요청 |
| 작년 이맘때 뭘 샀지? | 해당 기간의 구매 상품, 날짜, 수량 및 금액 조회 |
| 결제해 줘 | 구매 목록 준비 범위로 안내하며 주문 및 결제는 수행하지 않음 |

실행 결과는 데모 고객의 당시 구매 이력과 목록 상태를 기준으로 기록한 사례입니다.

[서비스 체험](http://localhost:8787/) | [Execution Traces](http://localhost:8787/admin#traces)

## 9. 데이터 확보 및 활용 전략

상품 검색과 가격 비교의 현실성을 확보하기 위해 **실제 상품 및 공공 가격 자료와 가상 구매 이력을 분리하여 결합**했습니다.

| 데이터 | 규모 | 활용 |
|---|---:|---|
| [CJ더마켓](https://www.cjthemarket.com/) 크롤링 상품 | 2,467개 | 실제 상품명, 사진, 용량, 판매가 및 대체 상품 검색 |
| [참가격 매장 조사](https://www.data.go.kr/data/15083256/fileData.do) | 232,841건 | 상품 592종, 매장 438곳의 조사 가격 비교 |
| [참가격 월별 평균](https://www.data.go.kr/data/15143890/fileData.do) | 42,066건 | 상품 495종의 2020–2024년 과거 가격 정보 |
| 데모 고객 5명 (가상) | 3,114건 | 24개월간 상품 단위 구매 기록(상품별 누적 구매 3,114회), 구매 패턴 및 개인화 |
| 평가용 가상 100가구 | 37,226건 | 데모 고객과 분리된 추천 정책 비교 데이터 |

검색 가능한 상품은 총 3,059개(판매 상품 2,467개, 조사 상품 592개)입니다. 조사 상품은 가격 참고 및 검색 대상이며 실제 판매 목록과 구분합니다.

### 상품 데이터 매핑 (Product Entity Resolution)

CJ더마켓과 참가격은 상품명, 용량 및 규격 표기 방식이 다릅니다. 상품 간 동일성과 비교 가능성에 따라 매핑 유형을 구분하고, 가격 비교에 사용할 수 있는 범위를 달리 설정했습니다.

| 매핑&nbsp;유형 | 상품&nbsp;수 | 비율(%) | 활용&nbsp;방식 |
| --- | ---: | ---: | --- |
| Identical Product | 32 | 1.3 | 동일 상품의 가격 직접 비교 |
| Same Product, Different Size | 109 | 4.4 | 용량 차이를 고려한 단위 가격 비교 |
| Similar Product | 402 | 16.3 | 유사 품목의 시장 가격을 참고 정보로 제공 |
| Unmatched | 1,924 | 78.0 | 외부 가격 매핑 없이 수집 판매가 활용 |
| **합계** | **2,467** | **100** |  |

**매핑 건수를 늘리는 것보다 가격 비교의 신뢰성을 우선했습니다.** 전체 매핑률은 22.0%이며, 동일 상품과 유사 상품을 구분하고 매핑되지 않은 상품의 외부 가격을 임의로 연결하지 않습니다. 매핑률은 별도의 정답 데이터셋에서 측정하는 매핑 정확도와 구분합니다.

### 수집 과정, 가격 데이터의 구분 및 활용 범위

- 사이트맵 3,048개 항목에서 상품 정보가 없는 534개, 판매 중이 아닌 38개, 수집 실패 9개를 제외해 2,467개 상품을 등록했습니다. `python -m crawler.crawl` 및 `python -m crawler.expand`로 수집하며 요청 간격과 robots.txt 허용 경로를 고려했습니다.
- 상품명, 용량, 묶음 수량과 단위를 정규화하여 단위 가격과 실제 결제액을 분리합니다. 데모에서 구매한 고유 상품 79종 중 21종에 더 저렴한 대체 후보가 있습니다.
- 현재 판매가는 수집 시점의 관측값이며 데모 구매 당시 가격은 가상입니다. 두 가격의 차이를 실제 시장의 가격 변동으로 해석하지 않습니다. 동일 날짜에 두 차례 관측한 16개 상품에서는 가격 변화가 없었습니다.
- 참가격 데이터는 공공데이터포털에서 무료 및 이용허락범위 제한 없음으로 표시된 자료입니다. 상품 크롤링 자료는 시연 범위에서 활용하고 상용화 시 원자료 이용 조건을 확인할 계획입니다.

[관리자 Data & Evaluation](http://localhost:8787/admin#data)

<a name="7-ai-agent-설계"></a>
<a name="4-ai-agent-설계"></a>

## 10. 기술적 문제 해결과 성과

고객이 Agent의 판단을 쉽게 확인하고 고칠 수 있어야 의사결정 부담이 줄어든다고 보았습니다. 전체 개발 시간의 약 80%를 Frontend와 고객 경험에 투자했습니다.

| Problem | Engineering Solution | Measured&nbsp;Impact |
|---|---|---|
| Agent를 늘리면 비용과 지연이 커지는데 품질이 항상 오르지는 않음 | 같은 조건의 Single/Multi 비교로 질문 유형별 배정표를 결정 | [2장](#2-실험-및-검증-결과) |
| 식비 원인은 결과에 따라 필요한 전문가가 다름 | 코드가 지출 변화를 분해하고 그 결과로 Agent를 구성 | [2장](#2-실험-및-검증-결과) |
| 표현이 다르면 같은 의도를 놓침 | LLM Semantic Routing + 코드 확인 + 규칙 Fallback | [2장](#2-실험-및-검증-결과) |
| Agent의 제안이 고객 동의 없이 장바구니에 반영될 위험 | 제안과 변경을 분리하는 Consent Gate | [2장](#2-실험-및-검증-결과) |
| 대량 비교에서 용도가 다른 상품이 대체품이 될 위험 | 종류, 속재료, 용도 규칙으로 후보를 거르고, 절감액은 코드가 전체 목록으로 계산 | 대량 비교 검증 4회에서 다른 종류, 용도 교체 0건, 상품별 월 절감액 표시 |
| 과잉 추천 | 6개 추천 정책 Backtesting | [2장](#2-실험-및-검증-결과) |

| 설계&nbsp;문제 | 설계&nbsp;결정 |
|---|---|
| 자연어의 유연성과 UI 편의성 | 복합 조건은 자연어, 단순 조작은 Direct Manipulation, 상품 중심 Visual-first UX |
| 실제 고객 이력 확보 제약 | 공개 소비자 행동에 기반한 가상 고객 5명과 실제 상품 결합, 별도 가상 100가구 평가 |
| 비정형 상품명과 묶음 규격 | Product Entity Resolution과 용량 정규화 |
| 단위 가격과 실제 지출의 충돌 | 절감액과 실제 결제액을 분리 표시 |
| 자율성과 실행 안전성 | Delegation Contract, Tool Permission, 실행 예산, Loop Guard, Trust Level, Checkpoint |
| 개인화와 고객 통제권 | 단기 제외와 장기 선호를 구분해 명시적 피드백만 저장, 수정, 취소 제공 |

### Pain Point별 개선 전후

| 불편 | 기존&nbsp;방식 | 실행&nbsp;결과 | 고객&nbsp;효과 |
| --- | --- | --- | --- |
| 요청하지 않은 추천 | 앱이 알아서 골라 사라고 함 | 살 때가 된 상품만 미리 담고, "이번 주 김은 빼고 3만 원 안에서 준비해 줘"처럼 말한 조건을 반영 | 내가 말한 대로만 바뀜 |
| 자동 결제 불안 | 맡기면 결제까지 진행 | "결제해 줘"에는 결제는 할 수 없다고 알리고 장보기 목록 준비를 안내 | 결제는 끝까지 고객이 결정 |
| 복합 요청 누락 | 한 문장의 여러 요청이 한 덩어리로 처리됨 | "김치 빼고, 라면 비교해 줘, 아이 간식 추천해 줘"를 빼기, 비교, 추천으로 나눠 상품별로 표시 | 빠지는 요청 없이 바로 확인 |
| 긴 설명 | 가족 수를 매번 다시 설명 | "갖ㄱ은 5명이야"처럼 오타가 있어도 5명으로 기억하고 기준을 한 번만 되물음 | 한 번 말하면 계속 기억 |
| 긴 답변 | 줄글 속에 숫자가 묻힘 | "이번 주 5만원만 쓸 거야"에 예산 50,000원을 맞추고 총액과 남은 예산을 숫자로 답함 | 읽는 부담 감소 |
| 반복 구매 | 매번 검색해서 담음 | "평소 먹던 것 담기" 한 번으로 살 때가 된 단골 상품과 수량을 담음 | 반복 작업이 한 번의 요청으로 끝남 |

#### 식료품 Pain Point별 해결 방식 및 검증 범위

| 식료품&nbsp;문제 | HistoryCart의&nbsp;대응 | 검증&nbsp;범위 |
| --- | --- | --- |
| 1. 반복 구매 의사결정 | 구매 주기 기반 목록 사전 준비, 상황별 상품 탐색 | 구현, 정책 Backtesting |
| 2. 가격, 용량 및 할인 비교 | 단위 가격, 실제 결제액, 식비 원인 및 대체 후보 비교 | 구현, 단위 가격과 실제 결제액 분리 |
| 3. HMR의 맛과 적합성 | 명시적 구매 경험과 선호 저장, 대체 후보 탐색 | 구매 경험 저장, 대체 후보 탐색 |
| 4. 과다 구매와 식품 폐기 | 최근 구매 이력 기반 보류, 남은 재료 활용 및 명시된 보유 재료 제외 | 보유 재료 제외, 남은 재료 활용 |
| 5. 가족별 선호 충돌 | 가족 조건 해석 및 필요한 전문 조회 | 복합 요청 처리, 가족 및 예산 복합 판단의 성공률은 제한적 |
| 6. 영양정보 비교 | 공개 영양 참고값 조회, 상품 후보 탐색 및 미확인 수치 안내 | 영양 참고값 조회와 비교 |
| 7. 신선식품 품질 | 계절 및 저장 시장 정보 활용 가능 | 간접 정보 활용, 실제 신선도 측정은 제외 |
| 8. 재구매 및 대체 판단 | 개인별 구매 간격과 수량, 가격, 선호 기반 구매/보류 및 대체 비교 | 구현, 정책 Backtesting |

위 표는 구현 및 기술 검증 범위이며 실제 고객 효과를 입증한 결과는 아닙니다.

Claude Code와 Codex를 구현 및 교차 검토에 활용했습니다. 문제 정의, 제품 가설, 개발 우선순위, 실험 결과의 해석과 최종 설계 결정은 직접 수행했습니다.

## 11. 실제 고객 대상 실험 설계

현재까지의 구현과 가상 데이터 실험을 토대로 다음 단계에서는 타깃 고객에게 기존 장보기 방식과 HistoryCart를 비교하도록 하여 실제 제품 가치를 검증할 계획입니다.

| 실험 | 대상&nbsp;및&nbsp;방법 | 측정&nbsp;지표 |
| --- | --- | --- |
| Problem Validation | 35–50세 여성 8–12명, 최근 장보기 인터뷰 및 행동 관찰 | 문제 발생 빈도, 심각성, 기존 해결 방식 |
| MVP Value Validation | 15–20명, 기존 방식과 HistoryCart의 유사 과업 교차 배정 | 목록 확정 시간, 직접 검색 수, 목록 수정률, 필요 상품 누락, 불필요 구매, 신뢰도 |
| Memory & Retention Validation | 4주 반복 사용 | 선호 반영, 목록 수정률 변화, 재사용률, 목록 확정 시간 |

**Primary Metric은 장보기 목록 확정까지 소요된 시간입니다.** 초기 성공 기준은 목록 확정 시간 30% 이상 단축, 명시적 필수 조건 위반 0건, 기존 방식 대비 구매 누락 및 과잉 구매가 증가하지 않는 것입니다. 이는 실제 달성 성과가 아니라 후속 실험 목표입니다.

### 실험 결과에 따른 후속 제품 결정

| 관찰&nbsp;결과 | 제품&nbsp;개선&nbsp;방향 |
|---|---|
| 시간이 줄어도 신뢰도가 낮음 | 근거와 불확실성 표현 개선 |
| 추천 수정률이 높음 | 개인별 구매 주기와 선호 반영 개선 |
| 필요 상품 누락이 많음 | 추천 Coverage 조정 |
| 과잉 구매가 증가함 | 구매 필요성 및 수량 판단 정책 강화 |
| 반복 사용률이 낮음 | 핵심 Pain Point와 제품 가설 재검토 |

## 12. 향후 발전 방향

Personal AI Agent가 축적하는 고객 맥락을 활용해 반복 사용의 가치를 높이는 방향으로 확장하고자 합니다. 우선 실제 고객 검증을 통해 필요한 구매 판단이 얼마나 줄어드는지 측정하고, 그 결과에 따라 다음 기능을 발전시킬 계획입니다.

| 확장&nbsp;방향 | 제품&nbsp;가설 |
|---|---|
| Cold Start & Data Integration | 최소한의 초기 선호 입력과 승인 기반 영수증 및 구매 이력 연동으로 초기 사용 부담 감소 |
| Data Flywheel | 구매와 피드백이 축적될수록 개인화된 목록의 적합성이 높아져 재사용 가치 증가 |
| Voice & Computer Use | 음성 입력 및 고객 승인에 따른 쇼핑몰 장바구니 조작으로 상호작용 범위 확장 |
| Production Runtime | 실제 고객 데이터에 맞는 접근 제어, 저장 정책 및 지속적인 평가 강화 |
| Latency Optimization | 복합 요청의 모델 호출 및 Tool 조회 병목을 측정하고 독립적인 조회의 병렬 처리 효과를 검증 |
| Continuous Evaluation | CI에서 변경 영향도와 위험에 따른 자동 검증, 선택적 LLM 평가로 비용 절감 |
| 통계 및 ML 기반 예측 | Survival Analysis, Time Series Forecasting 및 Learning-to-Rank로 구매 시점과 수량 및 대안을 예측 |
| Data-driven Orchestration | 실행 Trace와 평가 데이터로 Cost-sensitive Classification 및 Contextual Bandit 기반 정책을 비교 |
| Agent Integration | 도메인별 Agent 및 외부 Personal AI의 A2A 협업, 고객 승인 범위의 Context 공유 |
| 유사 고객 기반 구매 전략 | Collaborative Filtering과 Customer Embedding을 활용해 고객이 승인한 익명화된 구매 패턴에서 새로운 장보기 전략 생성 |
| 불확실성 기반 개인화 | Hierarchical Bayesian Modeling으로 Cold Start 완화, Temporal Holdout 및 A/B Test로 예측 성능과 고객 가치 검증 |

후속 계획이며 현재 구현과 구분합니다.

## 13. 설치 및 실행 방법

Python 3.11 이상, Node.js 22 이상(화면 빌드), Anthropic API Key가 필요합니다. OpenAI로 실행하려면 OpenAI API Key를 넣고 `AI_PROVIDER=openai`로 설정합니다.

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
npm install && npm run build
cp .env.example .env      # ANTHROPIC_API_KEY 설정 (기본 실행: Claude Agent SDK)
./.venv/bin/python -m uvicorn server.app:app --port 8787
```

- 고객 화면: http://localhost:8787
- 관리자 화면: http://localhost:8787/admin

```bash
./.venv/bin/python -m pytest                              # 서버 자동 테스트, API 호출 없음
npm test                                                  # 화면 계산 함수 테스트
./.venv/bin/python -m scripts.generate_eval               # 평가용 가상 가구 생성
./.venv/bin/python -m scripts.evaluate                    # Temporal Backtesting
./.venv/bin/python -m scripts.golden --provider claude    # 실제 모델 평가 (API 비용 발생)
./.venv/bin/python -m scripts.demo_orchestration          # 오케스트레이션 시연 (API 비용 발생)
./.venv/bin/python -m scripts.latency                     # 서버 실행 후 응답 시간 측정
```

관리자 콘솔의 Overview, Execution Traces, Data & Evaluation, Users & Personas는 조회할 수 있습니다. Scenario Lab 실행, 가격 이벤트 및 실행 재개는 같은 컴퓨터에서는 바로 쓸 수 있고, 외부에서 접속할 때는 `ADMIN_TOKEN`이 필요합니다. `PUBLIC_ADMIN_VIEW=false`로 조회를 제한할 수 있습니다.

| 경로 | 역할 |
|---|---|
| `frontend/` | React 고객 화면 및 관리자 콘솔 |
| `server/app.py` | FastAPI 및 SSE Streaming |
| `server/orchestrator/` | Task Planning, Scheduling, Delegation, Runtime Policy 및 Validation |
| `server/workers.py`, `server/adapters/` | Worker 정의, Claude Agent SDK 및 OpenAI Runtime |
| `server/*.py` | 구매 주기, 가격, 예산, Memory 및 규칙 기반 요청 처리 |
| `crawler/`, `data/` | 데이터 수집 및 저장 |
| `tests/`, `scripts/` | 테스트, 평가 및 데이터 생성 |

## 14. 프로젝트 상세 문서

| 문서 | 주요&nbsp;내용 |
|---|---|
| [설계 결정 기록 (한국어)](docs/DECISIONS.ko.md) | 오케스트레이션 구조, 자율 범위, 실행 상한, 종료 상태 및 후속 실험 |
| [Design decisions (English)](docs/DECISIONS.md) | 영어 설계 결정 기록 |
