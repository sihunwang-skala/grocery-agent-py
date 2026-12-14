# 설계 결정 기록

[English](DECISIONS.md) | [한국어 README](../README.md)

## Orchestration을 직접 구현

계획, DAG Scheduler, Delegation Contract, Tool Guard, 실행 한도, 검증, 종료 상태를 직접 구현했습니다. 외부 Orchestration Framework를 쓰지 않습니다. Claude Agent SDK는 개별 Worker의 모델 및 Tool 호출을 담당하며, 같은 Worker 정의를 OpenAI Adapter로도 실행합니다.

## 실행 방식은 질문 유형별로 선택

Multi-Agent를 기본값으로 두지 않습니다. 같은 조건의 비교에서 원인 분석 + 해결책만 Multi-Agent의 성공률이 높았습니다(9/9 vs 4/9). 이 유형은 Adaptive Multi-Agent, 대량 비교는 Parallel Multi-Agent, 나머지 복합 요청은 Generalist Single Agent로 보냅니다. 상세는 [README 8.12와 9.2](../README.md)를 참조합니다.

## 코드와 모델의 책임

정량 계산, 합계, 예산, 구매 주기, 권한, 실행 상한, 장바구니 변경 동의는 코드가 담당합니다. 뜻 파악, 복합 조건 해석, 대체 상품 판단은 모델이 담당합니다.

## 실행 상한

기본: Worker 6회, Tool 30회, Worker 90초, 실행 240초, 토큰 600,000, 비용 $0.5. 상품 전체 비교는 Worker 12회/Tool 90회, 전문 팀은 Worker 14회/Tool 60회.

## 자율 범위와 신뢰 경계

조회, 명시적 선호 저장, 되돌릴 수 있는 목록 편집만 허용합니다. 주문, 결제, 외부 발송은 구현하지 않았습니다. 장바구니는 고객이 요청했을 때만 바뀝니다. Tool Allowlist로 범위를 제한하고 권한 위반 시 신뢰 수준을 낮춥니다.

## Memory와 Context

고객의 명시적 선호와 구매 조건을 저장하고 Context Budget으로 긴 대화와 조회 결과를 제한합니다.

## 종료 계약

완료, 실패, 부분 결과, 제한 도달, 승인 필요를 구분하고 가능한 결과를 보존합니다.

## 의도적으로 넣지 않은 것

벡터 DB, 공용 MCP Gateway, 실시간 리뷰와 가격 감시는 현재 요구에 필요하지 않거나 데이터가 없어 적용하지 않았습니다. Demo Persona ID는 인증된 사용자 ID가 아니므로 운영 전 인증이 필요합니다.
