<h1 align="center">update-itda</h1>

<p align="center"><b>명령 하나로 클로드 코드(Claude Code), 코덱스(Codex CLI), Homebrew·winget 앱을 모두 업데이트하고, 실행 중인 세션까지 다시 켜서 새 버전을 적용합니다. 대화와 권한은 그대로입니다.</b></p>

<p align="center">
  <a href="#설치"><strong>설치</strong></a> ·
  macOS · Windows ·
  <a href="https://herdr.dev">herdr</a> ·
  <a href="#문제-해결">문제 해결</a> ·
  <a href="README.md">English</a>
</p>

<p align="center">
  <img src=".github/readme/demo.ko.webp" width="100%" alt="터미널 pane 세 개. 오른쪽에서 update-itda가 Homebrew 패키지를 업그레이드하고, 클로드 코드를 2.1.348에서 2.1.352로, 코덱스를 0.178.0에서 0.179.0으로 업데이트한 뒤 예전 버전으로 실행 중인 세션을 보여 준다. Enter를 누르면 왼쪽의 클로드 코드와 코덱스가 차례로 같은 대화 그대로 새 버전으로 다시 켜진다. 작업 중인 세 번째 세션은 건너뛴다.">
</p>
<p align="center"><sub>예시 세션으로 만든 시연 화면입니다. 오른쪽 문구는 도구가 실제로 출력하는 내용입니다.</sub></p>

`update-itda`를 입력하면 패키지를 업그레이드하고, 클로드 코드와 코덱스를 업데이트한 뒤, 예전 버전으로 실행 중인 세션을 찾아 쉬고 있는 것만 그 자리에서 같은 대화로 다시 켭니다.

추가로 설치할 것이 없는 Python 파일 하나입니다.

## 왜 만들었나요

클로드 코드와 코덱스는 업데이트해도 이미 켜 둔 세션에는 적용되지 않습니다. 여러 세션을 켜 두었다면 하나씩 종료하고, `--resume`으로 대화를 다시 찾고, 실행 옵션도 다시 입력해야 합니다.

- **업데이트만 하는 도구가 아닙니다.** `claude update`와 `brew upgrade`는 새 버전을 설치할 뿐입니다. update-itda는 켜 둔 세션까지 새 버전으로 바꿉니다.
- **권한이 넓어지지 않습니다.** 세션은 **지금** 모드로 다시 켜집니다. `--dangerously-skip-permissions`로 켰어도 plan 모드로 바꿔 두었다면 plan 모드로 돌아옵니다.
- **바쁜 세션은 건드리지 않습니다.** 작업 중이거나, 답을 기다리거나, 보내지 않은 글이 있는 세션은 건너뜁니다.

## 제공하는 기능

- **명령 하나로 전부.** macOS는 Homebrew, Windows는 winget, 이어서 클로드 코드, 코덱스, 켜 둔 세션까지 처리합니다.
- **같은 대화.** "마지막 대화"가 아니라 정확한 대화 ID로 다시 엽니다.
- **같은 화면.** pane을 닫지 않으므로 화면 분할, pane 라벨, herdr 에이전트 이름이 유지됩니다.
- **같은 옵션.** 허용 도구, `--add-dir`, MCP 설정, `-c` 설정 등을 유지합니다. 처음에 입력한 프롬프트는 다시 보내지 않습니다.
- **미리 보기.** `--check`는 무엇을 할지 보여 주기만 하고 아무것도 바꾸지 않습니다.
- **복구 방법.** 세션은 하나씩 다시 켭니다. 하나라도 돌아오지 않으면 나머지는 그대로 두고, 복구 명령을 `~/.update-itda/log.txt`에 남깁니다.

없는 프로그램이 있어도 실패하지 않고 그 단계만 건너뜁니다.

| 사용 환경 | 패키지 | 클로드 코드·코덱스 | 세션 재시작 |
|---|---|---|---|
| Homebrew나 winget, 그리고 [herdr](https://herdr.dev) | ✅ | ✅ | ✅ |
| Homebrew·winget 없음 | 건너뜀 | ✅ | ✅ herdr가 있으면 |
| herdr 없음 | ✅ | ✅ | 건너뜀 |

## 설치

Python 3.9 이상이 필요합니다.

**macOS**

```sh
mkdir -p ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/da-itda/update-itda/main/update_itda.py -o ~/.local/bin/update-itda
chmod +x ~/.local/bin/update-itda
```

**Windows** (PowerShell)

```powershell
$bin = "$HOME\.local\bin"
New-Item -ItemType Directory -Force $bin | Out-Null
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/da-itda/update-itda/main/update_itda.py -OutFile "$bin\update_itda.py"
Set-Content "$bin\update-itda.cmd" '@py -3 "%~dp0update_itda.py" %*'
```

먼저 확인만 해 보세요.

```sh
update-itda --check
```

화면 문구는 기본이 영어입니다. 한국어로 보려면 한 번만 실행하세요.

```sh
update-itda lang ko
```

update-itda를 새 버전으로 바꾸려면 설치 명령을 다시 실행합니다. 제거하려면 위에서 만든 파일과 홈 폴더의 `.update-itda` 폴더를 지웁니다.

## 사용법

```sh
update-itda                          # 패키지, 클로드 코드, 코덱스, 세션까지 모두
update-itda --check                  # 확인만, 아무것도 바꾸지 않음
update-itda restart                  # 세션 재시작만
update-itda --yes                    # 모든 질문에 기본값으로 답함
update-itda restart --pane w14:p1    # 이 pane만
update-itda restart --force          # 최신 버전 세션도 포함
update-itda lang ko                  # 앞으로 한국어로 표시
```

Windows에서는 패키지 업그레이드의 기본값이 **안 함**입니다. winget 목록에 원격 접속이나 인증 프로그램이 섞여 있는 경우가 많기 때문입니다. `y`를 입력하거나 `1 3 5-7`처럼 번호로 고르세요.

<details>
<summary><b>클로드 코드와 코덱스를 직접 업데이트하는 명령어</b></summary>

update-itda는 설치한 방법에 맞는 명령을 골라 실행합니다.

| 설치 방법 | 클로드 코드 | 코덱스 CLI |
|---|---|---|
| 공식 설치 스크립트, npm | `claude update` | `codex update` |
| Homebrew | `brew upgrade --cask claude-code` | `brew upgrade --cask codex` |
| winget | `winget upgrade Anthropic.ClaudeCode` | `winget upgrade OpenAI.Codex` |

그다음 켜 둔 세션마다 종료하고 `claude --resume` 또는 `codex resume`을 실행해야 합니다.

</details>

<details>
<summary><b>건너뛰는 세션</b></summary>

- 작업 중이거나 답을 기다리는 세션
- 입력창에 보내지 않은 글이 있거나 백그라운드 작업이 있는 세션 (번호로 직접 선택할 수 있음)
- 실행 중인 버전을 알 수 없거나 설치본보다 새 버전인 세션
- 셸 없이 실행되어, 끄면 pane까지 닫히는 세션
- 대화 ID나 권한 모드가 확실하지 않거나, 같은 대화가 여러 pane에 열린 세션
- 계정·서버 환경 변수를 따로 넣어 켠 세션 (macOS에서만 확인)

herdr, 터미널 앱, PowerShell, Python, Tailscale, OpenSSH는 실행 중에 바꾸면 연결이 끊길 수 있어 새 버전만 알리고 업그레이드하지 않습니다.

</details>

## 문제 해결

<details>
<summary><b><code>command not found: update-itda</code></b></summary>

`~/.local/bin`이 PATH에 없습니다. 아래 명령을 실행하고 터미널을 새로 여세요.

macOS:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Windows (PowerShell):

```powershell
[Environment]::SetEnvironmentVariable("Path", "$HOME\.local\bin;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")
```

</details>

<details>
<summary><b>클로드 코드 업데이트가 안 됨: 계속 "restart to update"가 나옴</b></summary>

그 세션을 건너뛴 것입니다. `update-itda restart --check`를 실행하면 옆에 이유가 나옵니다. 작업이 끝난 뒤 `update-itda restart`를 실행하세요.

</details>

<details>
<summary><b>세션이 다시 켜지지 않음</b></summary>

대화는 저장되어 있습니다. `~/.update-itda/log.txt`를 열어 마지막 복구 명령을 그 pane에서 실행하세요.

</details>

<details>
<summary><b>내 세션이 목록에 없음</b></summary>

[herdr](https://herdr.dev) 안에서 실행한 클로드 코드와 코덱스 세션만 다시 켤 수 있습니다. tmux, VS Code, 일반 터미널에서 켠 세션은 찾지 못합니다.

</details>

<details>
<summary><b>"다른 위치에 설치된 실행 파일"이라고 나옴</b></summary>

같은 프로그램이 두 곳에 설치되어 있고, 세션이 다른 쪽을 쓰고 있습니다. Windows에서는 npm으로 설치했을 때도 나옵니다. 그 세션은 건드리지 않으니 직접 다시 켜세요.

</details>

<details>
<summary><b>언어 바꾸기</b></summary>

기본은 영어이며, 컴퓨터의 언어 설정과 관계없이 직접 고른 언어로 나옵니다.

```sh
update-itda lang ko    # 앞으로 한국어로
update-itda lang en    # 영어로 되돌리기
update-itda lang       # 지금 언어 보기
```

`--lang ko`는 이번 실행에만 적용됩니다. 환경 변수 `UPDATE_ITDA_LANG`(`en` 또는 `ko`)이 있으면 저장한 설정보다 먼저 적용됩니다. 설정은 `~/.update-itda/settings.json`에 저장됩니다.

</details>

해결되지 않으면 `update-itda --check` 결과와 함께 [이슈를 남겨 주세요](https://github.com/da-itda/update-itda/issues). 공개하고 싶지 않은 프로젝트 이름은 지우고 올리세요.

## 시험 현황

세션 재시작은 macOS와 Windows에서 실제 클로드 코드·코덱스 세션으로 시험했습니다. Homebrew 업그레이드는 macOS에서 시험했습니다. winget 업그레이드 실행과, Homebrew나 winget으로 설치한 클로드 코드의 업데이트는 구현되어 있지만 실제 컴퓨터에서는 아직 시험하지 않았습니다. Linux는 시험하지 않았습니다.

## 개인정보

update-itda는 사용 기록을 수집하지 않고 직접 네트워크에 접속하지 않습니다(호출한 업데이트 프로그램은 접속합니다). 맞는 대화를 찾기 위해 컴퓨터에 저장된 클로드 코드와 코덱스의 대화 기록을 읽습니다. 로그에는 실행 옵션이 포함된 복구 명령이 남으며 홈 폴더에만 저장됩니다.

## 라이선스

[MIT](LICENSE). Anthropic, OpenAI, herdr와 관련이 없는 개인 프로젝트입니다.
