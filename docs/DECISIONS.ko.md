# 설계 결정 기록

[English](DECISIONS.md) | [한국어 README](../README.md)

## D0–D2. Architecture 및 Workflow-first

Custom Orchestrator의 계획, DAG Scheduler, Delegation Contract, Tool Guard, 실행 한도, 검증과 종료 상태는 직접 구현합니다. LangGraph 등의 외부 Orchestration Framework가 제어 흐름을 담당하지 않습니다. Claude Agent SDK는 개별 Worker 내부 모델 및 Tool 호출을 담당하며 OpenAI Adapter에서도 동일 Worker 정의를 활용합니다. 초기 두 전문 Worker 중심 구조는 D15의 운영 구조로 확장됐습니다.

## D3. 실행 상한

기본 실행 한도: Worker 6회, Tool 30회, Worker 90초, 실행 240초, 토큰 600,000, 비용 $0.5. 상품 전체 비교는 Worker 12회/Tool 90회, 전문 팀은 Worker 14회/Tool 60회로 경로별 상한을 적용합니다. 실행별 한도를 복사하여 다른 요청에 영향을 주지 않도록 합니다. 동일 입력 반복, 교대 반복 및 반복 실패를 제한합니다.

## D4. 자율 범위 및 신뢰 경계

조회, 명시적 선호 저장, 되돌릴 수 있는 목록 편집은 허용합니다. 주문, 결제, 외부 발송은 구현하지 않았으며 고객 승인 없이는 실행하지 않습니다. Tool Allowlist와 구조화된 결과를 기반으로 Scope를 제한하고 권한 위반 시 신뢰 수준을 낮춥니다.

## D5–D6. Memory, Context 및 모델 선택

고객의 명시적인 선호와 구매 조건을 저장하고 Context Budget으로 긴 대화와 조회 결과를 제한합니다. Router, 구매 판단 및 상품 판단은 역할별 모델 설정을 활용합니다. 정량 계산 및 검증은 코드에서 처리합니다.

## D7–D11a. 의도적으로 제한한 범위

벡터 DB, 별도 공용 MCP Gateway, 실시간 리뷰와 가격 감시 등은 현재 요구에 필요하지 않거나 데이터가 없어 적용하지 않았습니다. Claude SDK 내부 MCP Tool 등록은 외부 공용 MCP 서비스와 구분됩니다. OpenAI Prompt Cache Key는 사용하지만 Cache Hit Rate는 별도 측정하지 않았습니다. Demo Persona ID는 인증된 실제 사용자 ID가 아니므로 운영 전 인증 및 접근 제어가 필요합니다. Tool 결과는 실행 근거로 저장하며 비용 예약 및 반복 권한 위반을 코드에서 통제합니다.

## D12. 기본 장보기 병렬화 및 대량 상품 비교

구매 후보의 가격 확인이 독립적으로 가능하면 Purchase와 Product를 병렬 실행합니다. 수량 등 선행 결과가 필요한 요청에서는 순차 실행합니다. 이전 8개 요청의 반복 측정에서는 단일 방식과 병렬 방식의 중앙값이 11.5초, 12.2초였으므로 모든 요청에 병렬화의 속도 이점을 가정하지 않습니다. 17개 또는 19개 상품 전체 비교에서는 18.6초에서 13.3초로 감소했으며 평균 비용은 $0.058에서 $0.075로 증가했습니다.

## D13. 종료 계약

실행 완료, 실패, 부분 결과, 제한 도달, 승인 필요 상태를 구분합니다. 실패한 작업과 완료된 결과를 구분하여 가능한 결과를 보존하고 불필요한 재실행을 피합니다. 정확한 상태 계약 및 역사적 결정은 [영어 ADR](DECISIONS.md)과 `server/orchestrator/`를 참조합니다.

## D14. 상황별 장보기

5개 상황별 요청을 3회씩 비교한 결과, Single Worker 중앙값 5.5초, Planner와 분할 탐색 7.5초였습니다. 평균 비용도 $0.021과 $0.075로 단일 방식이 낮아 기본은 Single Worker입니다. 분할 탐색은 `ORCH_OCCASION_SPLIT=1` 실험 옵션으로 유지합니다.

## D15. 현재 Hybrid Agent Architecture

### 8.12 Execution Strategy Selection 및 Dynamic Orchestration

Task의 특성에 따라 가장 단순하면서 충분한 실행 방식을 선택하는 Hybrid Agent Architecture를 적용했습니다. 정형화된 요청은 규칙 기반으로 분기하고, 탐색 경로를 사전에 확정하기 어려운 경우 전문 Worker 또는 Coordinator의 판단을 활용합니다.

| 실행 방식 | 적용 기준 | 실행 구성 | 대표 고객 요청 |
|---|---|---|---|
| Deterministic Code | 정형화된 조회 및 명시적 조작 | 모델 호출 없이 코드 실행 | 장바구니 총액 알려 줘. |
| Workflow | 작업 순서와 검증 절차를 사전에 정의할 수 있음 | Intent, Purchase, Product 중 필요한 역할 및 코드 | 이번 주 장보기 준비해 줘. |
| Routing + Single Agent | 단일 전문 영역의 탐색과 판단 | 전문 Worker 1개 | 아이 도시락 5일치를 준비해 줘. |
| Parallel Multi-Agent | 독립적으로 분해 가능한 다수 상품 또는 복수 전문 작업 | Product Worker 분할 실행 또는 전문 Worker 병렬 실행 | 기사, 식비, 구매 습관을 종합해 절감 계획을 세워 줘. |
| Adaptive Multi-Agent | 중간 결과에 따라 후속 작업과 실행 경로가 달라짐 | Coordinator, 전문 Worker, 검증 및 결과 정리 | 식비 증가 원인을 조사하고 해결책을 찾아 줘. |

Parallel 및 Adaptive 실행은 별도 Orchestrator가 아니라 동일한 Scheduler와 전문 Worker를 재사용하는 협업 패턴입니다. 전문 영역이 명시된 계획 요청에서는 규칙으로 첫 Task를 최대 4개 선택해 병렬 실행하고, 원인 탐색처럼 조사 순서를 미리 정하기 어려운 요청에서는 Coordinator가 중간 결과를 보고 후속 Task를 제안합니다.

### Orchestration 최적화 및 실행 통제

| 최적화 및 안전장치 | 적용 방식 |
|---|---|
| Planning Bypass / Parallel Execution | 명확한 전문 작업은 초기 Coordinator 호출을 생략하고 독립 Task를 병렬 실행합니다. 기본 장보기에서도 독립적인 구매 분석과 가격 확인을 동시에 수행합니다. |
| Deterministic Prefetching | 조회 조건이 확정된 데이터를 코드에서 선조회하여 Worker Context에 전달하고 중복 Tool 호출을 줄입니다. |
| Fan-out / Fan-in | 전체 상품 비교는 Product Worker를 최대 4개 인스턴스로 분할하고 결과를 통합합니다. |
| Bounded Replanning / Early Termination | 조사 결과 기반 후속 판단을 최대 2회로 제한합니다. 규칙 기반 병렬 계획에서는 현재 후보의 절감액이 목표에 미달하면 부족액을 안내하고 불필요한 재계획을 생략하며, 예산 미충족 시 필요한 작업을 재위임합니다. |
| Evidence Grounding | 실제 조회한 Tool과 수치 근거를 확인하고 기사 출처와 날짜를 표시합니다. 상품은 검색 결과 또는 코드가 제공한 후보로 제한하고, 절약액과 합계는 코드에서 계산합니다. 모든 자연어 주장의 정확성까지 보장하는 것은 아닙니다. |
| Constraint Validation | 명시된 보유 재료를 구매 후보에서 제외하고, 답변과 장바구니 간 불일치를 줄이기 위한 검증 및 목록 표시를 적용합니다. |
| Execution Trace / Partial Result | 실행 방식, Task 변경, Tool 조회 및 사용량을 기록합니다. 결과 정리 실패 시 확보된 조사 결과를 반환하고 정보 부족을 명시합니다. |

실시간 뉴스 검색, 실제 상품 리뷰 조사 및 캘린더 계정 연결은 현재 구현 범위에 포함되지 않습니다. 가족 선호와 식단의 의미적 적합성은 전문 Worker의 판단을 활용하며, 실제 재고와 개별 상품의 정확한 영양 정보는 고객 확인이 필요합니다.

12개 운영 Agent/LLM 역할과 별도 실험용 Worker를 구분합니다. `ORCH_TEAM_SINGLE=1`, `ORCH_TEAM_LLM_PLAN=1`은 비교 실험 옵션입니다. 실행 전략 및 Runtime은 코드에서 통제합니다.

## D16. 전문 Agent 실행 비교 및 최적화

### 9.3 Single Agent vs Multi-Agent 및 Orchestration 최적화

복수 전문 영역의 독립적 조사와 동적 후속 판단이 필요한 요청을 선정했습니다. 동일 Python/Claude 실행 환경의 Single Agent 비교군, 기존 Multi-Agent, 개선 Multi-Agent를 비교했으며, 초기 비교와 후속 수정 후 측정을 구분합니다.

| 시나리오 | Single Agent | 기존 Multi-Agent | 개선 Multi-Agent |
|---|---:|---:|---:|
| M1. 기사, 식비, 구매 습관 기반 월 3만 원 절감 계획 | 22.0초 | 31.3초 | **14.8초** |
| M2. 가족 선호, 보유 재료, 저당 및 예산 기반 식단 | 29.0초 | 45.2초 | 21.6초 (초기 개선) |
| T09. 식비 증가 원인 및 해결책 | **14.2초** | 29.5초 | 25.7초 |

| 시나리오 | LLM 호출 (Single / 기존 Multi / 개선 Multi) | 비용 (USD, 동일 순서) |
|---|---|---|
| M1 | 2 / 9 / 5 | 0.0597 / 0.0928 / 0.0553 |
| M2 | 2 / 8 / 5 | 0.1092 / 0.1266 / 0.1387 |
| T09 | 2 / 7 / 7 | 0.0490 / 0.0538 / 0.0567 |

M1은 초기 병렬화에서 47.0초까지 지연됐으나, 절감 목표에 대한 불필요한 재위임을 제거한 후 14.8초로 줄었습니다. 기존 Multi-Agent 대비 52.7%, Single Agent 대비 32.7% 감소했습니다. 대체 상품 기준 월 8,300원 절감안을 반환했으며 30,000원 목표에는 21,700원이 부족했습니다. 목표 달성을 주장하지 않습니다.

M2 초기 Single Agent는 답변 검증 후 설명 반환에 실패했고 Multi-Agent의 추천 상품과 장바구니에도 불일치가 있었습니다. 후속 수정 후에는 Single 26.7초 (2회, $0.1039), Multi 26.3초 (6회, $0.1164)로 차이가 작았습니다. 기존 Multi 대비 최종 응답 시간은 41.8% 감소했으나 두 방식 모두 장바구니가 빈약했고 상품별 당류를 검증하지 못했습니다.

T09는 Single Agent가 시간과 비용에서 유리했고 Multi-Agent는 원인 분석을 더 상세히 설명했습니다. 전체 요청에 Multi-Agent를 적용할 근거로 해석하지 않습니다.

추가 기존 실험: 자주 구매한 17개 또는 19개 상품 비교에서 단일 Worker 대비 최대 4개 분할 Worker의 중앙값은 18.6초에서 13.3초로 감소했습니다 (4개 요청, 각 3회; 평균 비용 $0.058 → $0.075). 상황별 장보기에서는 단일 Worker 5.5초, 계획 및 분할 탐색 7.5초 (5개 요청, 각 3회)로 단일 실행을 기본값으로 유지했습니다.

**설계 결정:** 단일 영역은 Single Agent, 독립 작업은 Parallel Multi-Agent, 중간 결과에 따라 후속 조사가 필요한 경우 Adaptive Multi-Agent를 선택합니다.

**한계:** 신규 M1/M2/T09는 시나리오별 단일 측정이며 일부 재측정 시점과 Fallback 조건이 다릅니다. 합성 구매 기록 기반이므로 실제 고객의 절감액 및 만족도를 입증하지 않습니다. 이번 문서 정리에서 실행을 반복하지 않았습니다.

원자료: [초기 비교](../data/eval/arms/new-2026-12-13T15-12-02Z.json), [M1 재측정](../data/eval/arms/new-2026-12-13T15-12-45Z.json), [M2 최종 확인](../data/eval/arms/new-2026-12-13T15-24-35Z.json), [장기 목록 비교](../data/eval/arms/2026-12-13T14-13-03Z.json), [상황 비교](../data/eval/arms/occasion-2026-12-13T14-26-53Z.json).

## D17. 검증 및 남은 한계

개발 보고의 서버 273/273, 화면 16/16 테스트를 유지하며 문서 작업에서 재실행하지 않았습니다. 기존 OpenAI 32/33 및 46개 요청 Latency는 별도 측정 기록입니다. 식단 완전성, 실제 상품 영양 성분, 리뷰, 신선도 및 실제 고객 검증은 남아 있습니다. 자세한 문제 근거는 [README](../README.md)를 참조합니다.
