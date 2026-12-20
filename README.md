# skills

AI 코딩 에이전트용 포터블 스킬 모음입니다. 각 스킬은 `SKILL.md`의 프론트매터와 본문을 진입점으로 삼고, 필요한 세부 절차는 가까운 `references/`, `examples/`, `agents/` 디렉터리에 둡니다.

## 구성

```text
<skill-name>/
  SKILL.md          # 스킬의 호출 조건과 최상위 절차
  references/       # 상황별 세부 지침
  examples/         # 재사용 가능한 예시
  scripts/          # 결정적 검증·조작 스크립트
  agents/           # 런타임별 어댑터나 포팅 지침
```

모든 스킬이 모든 하위 디렉터리를 갖지는 않습니다. `SKILL.md`가 직접 가리키는 파일만 온디맨드로 읽는 것을 원칙으로 합니다.

스킬 디렉터리 밖에 따로 둔 템플릿은 없습니다. 다운스트림 프로젝트의 `AGENTS.md` 라우팅은 [`setup-sdlc`](setup-sdlc/SKILL.md)가 [`setup-sdlc/assets/agents-block.md`](setup-sdlc/assets/agents-block.md) 한 곳을 원본으로 써서 넣습니다.

## 스킬 목록

| 스킬 | 사용할 때 |
| --- | --- |
| [`codebase-design`](codebase-design/SKILL.md) | 모듈 경계, 인터페이스, 리팩터링, 테스트 가능성, 의존성 주입, 결합도를 설계하거나 검토할 때 |
| [`coding-quality-guardrails`](coding-quality-guardrails/SKILL.md) | Go, Python, Java/Kotlin, TypeScript 작업에서 품질 저하, 테스트 게이밍, 과한 추상화, 약한 검증을 막아야 할 때 |
| [`compound-learning`](compound-learning/SKILL.md) | 완료·검증된 작업(태스크, 리뷰, 버그 수정, 설계 결정, 디버깅)에서 재사용 가능한 학습을 `_workspace/<task>/compound-learning.md`와 `docs/solutions/` 문서로 증류할 때. 진행 중 작업·불확실한 결과에는 미사용 |
| [`diagnosing-bugs`](diagnosing-bugs/SKILL.md) | 버그, 회귀, 플래키 테스트, 실패 테스트, 깨진 UI 흐름, 성능 저하를 증거 기반으로 진단할 때 |
| [`domain-modeling`](domain-modeling/SKILL.md) | 도메인 용어, 글로서리, ADR, 컨텍스트 문서, 네이밍을 정렬할 때 |
| [`flow-design`](flow-design/SKILL.md) | 새 로직의 분기, 부수효과, 순서 제약을 pseudocode나 Mermaid 다이어그램으로 고정하거나 기존 흐름을 문서화할 때 |
| [`migrate-to-go`](migrate-to-go/SKILL.md) | 레거시 코드베이스(C++, Fortran, Java, Python, C, Shell)를 `CGO_ENABLED=0`·zero-`unsafe` Pure Go 아키텍처로 분석·설계·마이그레이션하고, 테스트 자가 치유·A/B 패리티·Go PGO(`default.pgo`) 벤치마크 텔레메트리와 인터랙티브 HTML 인포그래픽 리포트를 생성할 때 |
| [`oss-study`](oss-study/SKILL.md) | 오픈소스 코드베이스를 Diátaxis 기반 4가지 질문 모드로 구조화해 학습할 때 |
| [`overengineering-review`](overengineering-review/SKILL.md) | 새 추상화가 후속 회귀를 3건 이상 유발하거나, 테스트 통과 후 커밋 전 영속 필드·인터페이스 메서드·라이프사이클 상태·호환성 분기·과한 테스트 매트릭스가 추가됐을 때 불필요한 복잡도를 검토할 때. 단순화가 명시적으로 요청되지 않는 한 read-only |
| [`planning-grill`](planning-grill/SKILL.md) | 모호한 계획·결정을 실행 전에 한 번에 한 질문씩 캐물어 합의에 도달할 때. 사실은 직접 조사하고 결정만 사용자에게 넘김. 파일은 만들지 않음 |
| [`ready-code-review`](ready-code-review/SKILL.md) | 사람 또는 AI 리뷰어에게 줄 리뷰 컨텍스트, severity 정책, false-positive 억제 규칙, 리뷰 프롬프트를 준비할 때 |
| [`setup-sdlc`](setup-sdlc/SKILL.md) | 사용자가 명시적으로 요청했을 때 다운스트림 프로젝트를 intent·spec·티켓·계획 흐름에 맞게 준비할 때. `AGENTS.md` 관리 구역, `.scratch/.tracker`, `.scratch/` ignore 예외, Claude Code의 `plansDirectory`를 한 번의 승인으로 맞추고, 다시 실행하면 자기 몫만 갱신 |
| [`to-intent`](to-intent/SKILL.md) | 사용자가 명시적으로 요청했을 때 대화에서 합의된 문제·결과·제약·엣지 케이스·검증 방법을 `.scratch/<feature-slug>/intent.md` 하나로 정리할 때. 항상 로컬 파일이고 `to-spec`의 출발점이 됨 |
| [`to-issues`](to-issues/SKILL.md) | 사용자가 명시적으로 요청했을 때 스펙을 승인된 원격 또는 공유 Markdown 티켓으로 쪼갤 때 |
| [`to-spec`](to-spec/SKILL.md) | 사용자가 명시적으로 요청했을 때 대화에서 합의된 문제·해법·유저 스토리·설계를 스펙 하나로 정리해 `.scratch/.tracker`가 가리키는 곳에 게시할 때 |
| [`writing-great-skills`](writing-great-skills/SKILL.md) | `SKILL.md` 작성, 스킬 리뷰, 런타임 포팅, 트리거 문구, 점진적 공개 구조를 다듬을 때 |

## 설치

이 저장소 또는 개별 스킬 디렉터리를 Codex, Claude, Gemini 등 각 에이전트 런타임이 인식하는 스킬 경로에 둡니다. 설치 경로와 로드 방식은 런타임마다 다르지만, 이 README의 운영 모델은 동일합니다.

| 런타임 | 전역 스킬 경로 |
| --- | --- |
| Claude | `~/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| Gemini | `~/.gemini/skills/` |

권장 방식은 저장소를 한 곳에 두고 각 스킬을 심볼릭 링크로 거는 것입니다. 링크는 저장소를 고치는 즉시 반영되므로 사본이 뒤처지지 않습니다.

```bash
REPO=~/path/to/skills
DEST=~/.claude/skills

for d in "$REPO"/*/; do
  name=$(basename "$d")
  case "$name" in _workspace|examples) continue ;; esac
  ln -sfn "$d" "$DEST/$name"
done
```

사본으로 설치했다면 저장소를 고칠 때마다 직접 동기화해야 합니다. 이때 **삭제된 스킬이 남는 것**이 가장 흔한 사고입니다. 설치본에만 남은 옛 스킬은 계속 로드되고, 없어진 스킬을 가리키는 라우팅과 함께 조용히 오작동합니다.

```bash
REPO=~/path/to/skills
DEST=~/.claude/skills

# 추가·수정만 반영
for d in "$REPO"/*/; do
  name=$(basename "$d")
  case "$name" in _workspace|examples) continue ;; esac
  rsync -a --delete "$d" "$DEST/$name/"
done
```

`--delete`는 스킬 하나 안쪽에만 겁니다. 스킬 경로 전체에 걸면 이 저장소에서 오지 않은 다른 스킬까지 지웁니다.

저장소에서 스킬을 삭제했다면 설치본에서도 직접 지워야 합니다. 무엇이 남았는지는 아래로 확인합니다.

```bash
skill_names() { (cd "$1" && ls -d */) | tr -d / | grep -vE '^(_workspace|examples)$' | sort; }

comm -13 <(skill_names "$REPO") <(skill_names "$DEST")
```

출력된 이름 중 이 저장소에서 삭제한 스킬만 골라 지웁니다. 다른 출처의 스킬도 함께 나오므로 목록을 그대로 `rm`에 넘기지 마세요.

설치는 스킬 파일을 사용할 수 있게 만드는 단계입니다. 실제 운영에서는 아래처럼 전역 프롬프트와 프로젝트별 프롬프트를 나눠 라우팅 규칙을 둡니다.

## 프롬프트 배치

### 전역 프롬프트

전역 프롬프트에는 모든 프로젝트에서 공통으로 쓸 스킬 트리거만 짧게 둡니다. 긴 절차나 프로젝트별 조합 순서는 전역 프롬프트에 넣지 않습니다.

| 런타임 | 전역 프롬프트 예시 |
| --- | --- |
| Codex | `~/.codex/AGENTS.md` |
| Claude | `~/.claude/CLAUDE.md` |
| Gemini | `~/.gemini/GEMINI.md` |

```markdown
## Coding Skills

Apply these when their trigger conditions are met:

| Skill | Apply when |
| --- | --- |
| `coding-quality-guardrails` | Writing, modifying, or reviewing code. |
| `diagnosing-bugs` | Debugging bugs, regressions, flaky behavior, or failing tests. |
| `flow-design` | Pseudocode, logic/flow plans, diagrams, or new logic with branches, side effects, resource lifecycles, or ordering constraints. |
| `codebase-design` | Designing module boundaries, refactoring, or shaping interfaces. |
| `planning-grill` | Stress-testing a fuzzy plan, decision, or idea into a shared understanding, one question at a time. |
| `setup-sdlc` | Preparing a project for the intent → spec → tickets → plan chain — the managed `AGENTS.md` block, `.scratch/.tracker`, `.scratch/` ignore exceptions, and plan storage — when the user explicitly asks. Safe to re-run. |
| `to-intent` | Turning what the conversation settled into `.scratch/<feature-slug>/intent.md` — problem, outcomes, constraints, edge cases, verification — when the user explicitly asks. `to-spec` reads it as the spec's source. |
| `to-spec` | Turning what the conversation settled into one spec — problem, solution, user stories, implementation and testing decisions — and publishing it to the destination configured in `.scratch/.tracker`, when the user explicitly asks. It does not create the work breakdown. |
| `to-issues` | Cutting that spec into approved remote or shared local Markdown tickets when the user explicitly asks. |
| `domain-modeling` | Aligning terminology or doing domain modeling. |
| `ready-code-review` | Preparing review context, reviewer instructions, prompts, severity calibration, or false-positive suppression before a human or AI review. |
| `overengineering-review` | Reviewing a change for unnecessary abstractions, duplicated policy, or scope expansion — during implementation after a new abstraction causes 3+ follow-up regressions, or after tests pass and before commit when persisted fields, interface methods, lifecycle states, or compatibility branches were added. |
| `compound-learning` | Capturing reusable learnings into the task workspace and `docs/solutions/` after a non-trivial task, review, bug fix, or debugging session is verified. |
```

### 프로젝트별 프롬프트

프로젝트별 프롬프트에는 그 repo에서 어떤 스킬을 어떤 순서로 조합할지만 둡니다. 새 프로젝트에는 `setup-sdlc`를 실행해 `<!-- skills:begin -->`과 `<!-- skills:end -->` 사이의 관리 구역을 넣습니다. 구역 밖은 팀이 쓰는 자리라 setup이 건드리지 않고, 다시 실행하면 구역 안만 최신으로 바뀝니다. setup을 쓰지 않는 런타임이면 같은 파일을 복사해 프로젝트 프롬프트 파일명에 맞게 옮겨 씁니다.

| 런타임 | 프로젝트 프롬프트 예시 |
| --- | --- |
| Codex | `<repo>/AGENTS.md` |
| Claude | `<repo>/CLAUDE.md` |
| Gemini | `<repo>/GEMINI.md` |

이 저장소 자체의 [AGENTS.md](AGENTS.md)는 스킬 저장소 특화 라우팅이라, 일반 프로젝트에는 `setup-sdlc`의 관리 구역이 맞습니다.

### 프로젝트별 트래커 설정

`to-spec`과 `to-issues`는 팀이 Git으로 공유하는 `.scratch/.tracker` 한 곳에서 게시 위치를 읽습니다. git remote로 추측하지 않습니다. `.scratch/.tracker`, `.scratch/*/intent.md`, `.scratch/*/spec.md`, `.scratch/*/issues/`, `.scratch/*/plan.md`, `.scratch/*/plans/`는 Git의 ignore 대상이면 안 됩니다. 설정은 한 줄에 `key: value` 하나씩 씁니다.

```text
provider: github
target: owner/repository
ready-label: ready-for-agent
```

설정 형식과 실패 규칙은 [`to-issues/references/tracker-config.md`](to-issues/references/tracker-config.md) 한 파일이 소유하고, `to-spec`은 `../to-issues/references/tracker-config.md`로 그 파일을 읽습니다 — 두 스킬은 같은 스킬 경로에 함께 설치하세요.

`provider`는 `local`, `github`, `gitlab`, `jira` 중 하나입니다. 원격 provider에는 `target`이 필요합니다. `ready-label`은 선택 항목이며, 없으면 스펙에도 티켓에도 어떤 라벨도 붙이지 않습니다. 토큰·비밀번호·개인 키·webhook URL·인증 정보가 든 연결 문자열은 넣지 않습니다. 설정에 인증 정보가 보이면 키 이름만 알리고 아무것도 쓰지 않고 멈춥니다.

`provider: local`이면 스펙은 `.scratch/<feature-slug>/spec.md`, 티켓은 `.scratch/<feature-slug>/issues/NN-*.md`로 갑니다. 한 폴더 안에서 부모와 자식이 파일로 구분됩니다.

**Jira는 Confluence와 같이 씁니다.** Jira 이슈는 긴 스펙을 담는 그릇이 못 되고, 반대로 Confluence 페이지는 Jira 이슈의 부모가 못 됩니다. 그래서 선택 키 `spec-target` 하나로 스펙과 부모를 갈라놓습니다. `provider: jira`가 아닐 때 이 키가 있으면 잘못된 설정입니다.

```text
provider: jira
target: your-company.atlassian.net/PROJ
spec-target: your-company.atlassian.net/wiki/spaces/ENG
ready-label: ready-for-agent
```

`spec-target`은 Confluence space를 가리키거나, 그 안의 기존 페이지 하나를 가리킵니다. space를 가리키면 스펙 페이지들이 **씨앗 페이지** 아래에 매달립니다 — 스펙 전부를 담는 인덱스 페이지 하나로, 첫 사용에 만들어집니다. 기본 제목은 `Specs`이고, 본문에 규칙을 적습니다: 자식 페이지 하나가 스펙 하나, 작업 분해는 Jira에 있음. 같은 제목 페이지가 이미 둘이면 멈춥니다 — 애매한 부모는 부모가 아닙니다. 페이지를 직접 가리키면 그 페이지가 부모이고 씨앗은 안 만듭니다.

이 설정에서 `to-spec`이 만드는 객체는 셋이고, 앞이 성공해야 다음으로 갑니다.

| 순서 | 객체 | 내용 |
| --- | --- | --- |
| 1 | Confluence 씨앗 페이지 | 없을 때만. 스펙 인덱스 |
| 2 | Confluence 스펙 페이지 | 스펙 본문. 씨앗의 자식 |
| 3 | Jira 부모 이슈 | 프로젝트 기본 표준 타입(Task, 없으면 Story). 본문은 스펙 페이지 링크 |

**epic은 만들지 않습니다.** epic은 팀이 이미 더 큰 묶음에 쓰는 계획 단위이고, 만들 권한도 흔히 제한됩니다. 스펙 하나는 보통 이슈 하나이고, 티켓들이 그 아래 자식(도구가 지원하면 sub-task)으로 붙습니다.

부모 이슈를 `to-spec`이 만드는 것이 핵심입니다. 그래서 `to-issues`는 한 줄도 안 바뀝니다 — "to-spec이 게시한 이슈가 부모"라는 규칙이 그대로 맞습니다. 이슈 타입은 승인 화면에 띄워 사람이 고칠 수 있게 하고, 연결 도구가 프로젝트 기본 타입을 못 알아내면 추측하지 않고 묻습니다.

설정이 없으면 승인 화면에 `provider: local` 설정과 그 로컬 경로 계획을 함께 보여줍니다. 잘못된 provider, 빠진 원격 target, 사용할 수 없는 연결 도구도 이유를 알린 뒤 같은 로컬 경로를 제안합니다. 기존 설정은 덮어쓰지 않습니다. 원격에 이슈나 페이지를 하나라도 만든 뒤 실패하면 로컬 복사본을 만들지 않고, 되돌리지도 않고, 만들어진 것과 실패를 보고합니다 — 팀이 볼 수 있는 반쪽 스펙이 조용한 롤백보다 낫습니다.

## 계획 파이프라인

모호한 의도에서 실행 준비까지 네 단계입니다. 각 스킬은 한 가지만 하고, 앞 단계 산출물만 읽습니다.

```text
[프로젝트 준비] (명시적 요청, 처음 한 번) setup-sdlc   라우팅·트래커·ignore 예외·계획 저장 위치 설정
[모호한 의도]
  → planning-grill   대화로 합의 도출 (파일 안 만듦)
  → (명시적 요청) to-intent   합의를 intent.md로 정리 (항상 로컬)
  → (명시적 요청) to-spec     합의를 스펙 하나로 정리해 게시
  → (명시적 요청) to-issues   그 스펙을 티켓으로 쪼개 같은 곳에 게시
[실행]
```

`setup-sdlc`, `to-intent`, `to-spec`, `to-issues`는 사용자가 명시적으로 부를 때만 실행됩니다 — frontmatter에 `disable-model-invocation: true`가 걸려 있어 모델이 스스로 부르지 못합니다. 팀에 보이는 곳에 쓰는 스킬이라 발동을 사람이 쥐고 있습니다. `planning-grill`은 그 제한이 없어 모델이 먼저 제안할 수 있고, 파일도 만들지 않습니다. 스펙 없이 `to-issues`를 부르면 먼저 `to-spec`을 씁니다.

**실행은 스킬이 아닙니다.** 유닛을 subagent에 넘기는 건 어차피 agent가 하는 일이고, 거기서 기본값이 틀리는 지점만 규칙으로 적어두면 됩니다 — `AGENTS.md`의 `## Delegating To Subagents` 일곱 줄. 항상 컨텍스트에 있으니 검색될 필요가 없고, 그래서 스킬보다 확실하게 걸립니다. 담긴 것: 병렬 subagent마다 worktree 하나, worktree가 복사 못 하는 것(같은 DB·포트·외부 서비스), 파일이 안 겹쳐도 합치면 깨지는 경우, 병합은 안 하고 브랜치만 보고, Out of Scope만 프롬프트에 그대로 복사, 검증 출력 없는 성공 주장 거부, 그리고 혼자 순서대로 다 하는 것도 정상이라는 것.

**작업 유닛은 파일 목록을 갖지 않습니다** — 구현이 어느 파일을 건드릴지는 짜보기 전엔 아무도 모르고, 미리 적은 목록은 subagent를 막거나 무시당하거나 둘 중 하나입니다. 울타리는 목표 한 문장과 부모의 Out of Scope이고, 건드린 파일은 subagent가 끝나고 보고합니다.

**스펙은 문서 하나입니다.** 템플릿은 mattpocock의 `to-spec`을 그대로 따릅니다 — Problem Statement, Solution, User Stories, Implementation Decisions, Testing Decisions, Out of Scope, Further Notes. 문제와 해법은 사용자 관점으로 쓰고, 만드는 방법은 Implementation Decisions에 둡니다. 설계 노트에는 파일 경로도 코드 조각도 넣지 않습니다 — 주변 산문보다 빨리 낡습니다. 모듈과 인터페이스 이름으로 씁니다. 예외는 프로토타입이 뽑은 조각 하나로, 산문보다 결정을 더 정확히 고정할 때(상태 기계, reducer, 스키마, 타입 모양)만 결정이 담긴 부분만 넣습니다.

스펙은 작업 분해를 담지 않습니다. 그건 `to-issues`의 몫입니다.

User Stories는 길게, 기능의 모든 면을 덮도록 씁니다. 스토리가 없는 동작은 아무도 만들지 않습니다.

버그 수정은 Problem Statement에 재현과 현재 동작을, Solution에 기대 동작을 씁니다.

**자동 검사 대신 사람이 네 번 승인합니다.** `to-spec`은 테스트를 붙일 seam을 그려 확인받고, 게시 전에 provider·대상·라벨을 보여줍니다. `to-issues`는 쪼갠 목록을 번호로 제시해 굵기와 의존 관계를 묻고, 쓰기 전에 다시 대상과 티켓 목록을 보여줍니다. 스펙에 규칙을 더 얹어 자기가 자기를 검사하게 만드는 대신, 이미 방에 있는 사람에게 보여줍니다.

`to-issues`는 유닛을 **수직 슬라이스**로 자릅니다 — 한 층만 훑는 게 아니라 스키마·API·UI·테스트를 관통하는 좁고 완결된 경로. 예외는 넓은 리팩터입니다. 컬럼 이름 변경처럼 호출부 수천 개가 한 번에 깨지는 기계적 변경은 수직 슬라이스로 만들 수 없으니 expand–contract로 늘어놓습니다 — 새 형태를 옆에 추가하고, 호출부를 배치로 옮기고, 마지막에 옛 형태를 지웁니다. 각 배치가 자기 유닛이고 앞 단계에 의존합니다.

산출물의 산문 — 문제, 해법, 스토리, 설계 노트 — 은 사용자 언어로 씁니다. 섹션 제목·명령·파일 경로는 검색 대상이라 그대로 둡니다.

`planning-grill`은 저장소가 답할 수 있는 사실은 직접 조사하고, 결정만 한 턴에 하나씩 사용자에게 묻습니다. 모든 질문에 추천 답과 **틀렸을 때의 대가**를 함께 적어, 사용자가 후속 질문 없이 비용을 보고 판단하게 합니다.

```text
Recommended: per-API-key, with a per-IP fallback for unauthenticated routes.
If wrong: authed clients behind one shared IP throttle each other.
```

스펙과 티켓 생성은 팀에 보이므로 두 스킬 모두 첫 쓰기 전에 승인을 받습니다. `to-spec`은 만들 객체를 전부 — Jira+Confluence면 씨앗 페이지·스펙 페이지·부모 이슈와 그 타입까지 — 그리고 라벨을 보여줍니다. `to-issues`는 provider·대상·부모 작업·티켓 수·제목·의존 순서를 보여줍니다. GitHub와 GitLab은 연결된 도구를 먼저 쓰고 이미 인증된 `gh`/`glab`를 대안으로 허용합니다. Jira와 Confluence는 연결된 Atlassian 도구를 사용하며, CLI 대안은 없습니다 — 도구가 준비 안 됐으면 사용 불가로 보고 로컬로 물러납니다.

## 유지보수 원칙

변경 원칙:

- 스킬 본문은 최상위 절차만 담고, branch-specific 세부 사항은 직접 링크된 reference 파일에 둡니다.
- 예시, 템플릿, 스크립트, 자산은 해당 스킬 가까이에 둡니다.
- 문서만 바꾸는 작업은 구조 검사와 targeted `rg` 검색으로 검증합니다.
- 기존 README, `AGENTS.md`, skill frontmatter, `_workspace/` 작업 기록에서 확인한 근거를 우선합니다.

## 출처

`codebase-design`, `diagnosing-bugs`, `domain-modeling`, `planning-grill`, `writing-great-skills`는 Matt Pocock의 [`mattpocock/skills`](https://github.com/mattpocock/skills) commit `5d78bd0`를 기반으로 적용했습니다. `planning-grill`은 그중 `grilling` 스킬을 거의 그대로 따르되, 추천 답에 틀렸을 때의 대가를 함께 적는 규칙 하나를 더했습니다.

`to-spec`도 같은 저장소의 `to-spec`을 따릅니다. 스펙 템플릿은 그대로 두고 세 곳만 이 저장소에 맞췄습니다 — `/setup-matt-pocock-skills`로 받던 트래커·라벨 어휘를 `.scratch/.tracker`에서 읽고, 게시 전 승인 단계를 넣고, 원격을 쓸 수 없을 때 `.scratch/<feature-slug>/spec.md`로 물러납니다.

Interview → spec 분리는 Q00의 [`ouroboros`](https://github.com/Q00/ouroboros/blob/main/README.ko.md)에서 영향을 받았고, 이 저장소에서는 LLM 점수 대신 `planning-grill` → `to-intent` → `to-spec` → `to-issues` 단계 분리로 적용했습니다.

`compound-learning`은 [`tae2089/agent-team`](https://github.com/tae2089/agent-team)의 `recipe-agent-team-compound-learning` 스킬 commit `2354d37`을 agent-team CLI 의존 없이 포터블하게 적응했습니다.

`migrate-to-go`는 Google의 [`google/skills`](https://github.com/google/skills/tree/main/skills/developers/migrate-to-rust) `migrate-to-rust` 스킬(Apache-2.0)을 Pure Go(`CGO_ENABLED=0`, zero `unsafe`, `go test -race`/`-fuzz`, `default.pgo` 기반 Go PGO) 워크플로와 텔레메트리에 맞게 포팅했습니다.
