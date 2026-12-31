"""사진 회오리: 설치, 정리, 화면 열기를 한 파일로. 맥과 윈도우에서 같은 명령을 쓴다.

  python3 start.py setup                       설치 (처음 한 번)
  python3 start.py sort "<사진 폴더>" [--limit N]  사진 읽기 → 겹친 사진 찾기 → 볼 그림 만들기
  python3 start.py finish                      폴더에 복사 → 회오리 화면 열기
  python3 start.py open                        화면만 다시 열기
  python3 start.py stop                        화면 끄기

원본 사진은 읽기만 한다.
"""
import glob, json, os, shutil, subprocess, sys, time, urllib.request, webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
WIN = os.name == "nt"
PY = os.path.join(ROOT, ".venv", "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
DATA, WORK = os.path.join(ROOT, "dashboard", "data"), os.path.join(ROOT, "work")
PIDFILE = os.path.join(WORK, "server.pid")
URL = "http://127.0.0.1:%s/" % os.environ.get("PORT", "8765")
ENV = {**os.environ, "PYTHONUTF8": "1"}


def script(name, *args):
    if subprocess.run([PY, "-u", os.path.join(ROOT, "scripts", name), *args], cwd=ROOT, env=ENV).returncode:
        sys.exit(f"{name}에서 멈췄어요. 위에 나온 말을 확인해 주세요.")


def read(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def setup():
    if sys.version_info < (3, 9):
        sys.exit("파이썬 3.9 이상이 필요해요.")
    if not os.path.exists(PY):
        subprocess.run([sys.executable, "-m", "venv", os.path.join(ROOT, ".venv")], check=True)
    subprocess.run([PY, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r",
                    os.path.join(ROOT, "requirements.txt")], check=True)
    print("설치 끝")


def sort(folder, *limit):
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        sys.exit(f"폴더를 찾지 못했어요: {folder}")
    if not os.path.exists(PY):
        setup()
    for f in ("labels.json", "dupes.json"):  # 지난번 결과가 새 사진에 섞이지 않게
        if os.path.exists(os.path.join(DATA, f)):
            os.remove(os.path.join(DATA, f))
    for d in ("labels", "sheets"):
        shutil.rmtree(os.path.join(WORK, d), ignore_errors=True)
    if os.path.exists(os.path.join(WORK, "overrides.json")):
        os.remove(os.path.join(WORK, "overrides.json"))
    script("scan.py", folder, *limit)
    script("dupes.py")
    script("sheets.py")
    os.makedirs(os.path.join(WORK, "labels"), exist_ok=True)
    sheets = sorted(glob.glob(os.path.join(WORK, "sheets", "*.jpg")))
    print(f"\n다음 할 일: 아래 그림 {len(sheets)}장을 직접 보고 work/labels/에 답을 쓴 다음 finish를 실행")
    print("\n".join(sheets))


def finish():
    inv, src = read(os.path.join(DATA, "inventory.json"), []), read(os.path.join(DATA, "source.json"), {})
    if not inv:
        sys.exit("먼저 sort를 실행해 주세요.")
    kinds = {c["key"]: c["kind"] for c in read(os.path.join(ROOT, "categories.json"), [])}
    labels = {}
    for f in glob.glob(os.path.join(WORK, "labels", "*.json")):
        labels.update(read(f, {}))
    bad = [str(r["id"]) for r in inv if kinds.get(labels.get(str(r["id"]))) != r["kind"]]
    if bad:  # 빠진 사진이 엉뚱한 폴더로 조용히 들어가지 않게 멈춘다
        sys.exit(f"답이 없거나 폴더 이름이 틀린 사진 {len(bad)}장: {', '.join(bad[:60])}\n이 번호만 다시 보고 채워 주세요.")
    script("apply.py", src["source"].rstrip("/\\") + " (정리본)")
    open_page("?auto&d=10")


def running():
    try:
        with urllib.request.urlopen(URL + "api/state", timeout=2) as r:
            state = json.load(r)
            return state if "categories" in state else None
    except (OSError, ValueError):
        return None


def open_page(query=""):
    state = running()
    if state and state.get("sorted") != read(os.path.join(DATA, "source.json"), {}).get("sorted"):
        sys.exit("다른 폴더에서 켠 사진 회오리 화면이 남아 있어요. 그 폴더에서 stop을 하거나, PORT=8766을 앞에 붙여 다시 실행해 주세요.")
    if not state:
        os.makedirs(WORK, exist_ok=True)
        quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        extra = {"creationflags": 0x00000208} if WIN else {"start_new_session": True}  # 대화가 끝나도 화면 유지
        p = subprocess.Popen([PY, os.path.join(ROOT, "scripts", "server.py")], cwd=ROOT, env=ENV, **quiet, **extra)
        with open(PIDFILE, "w") as f:
            f.write(str(p.pid))
        for _ in range(40):
            if running():
                break
            time.sleep(0.25)
        else:
            sys.exit("화면을 켜지 못했어요. 다른 프로그램이 8765번을 쓰면 PORT=8766을 앞에 붙여 다시 실행해 주세요.")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(URL + query)
    print("화면 주소:", URL + query)


def stop():
    if not running():
        return print("켜진 화면이 없어요.")
    if not os.path.exists(PIDFILE):
        sys.exit("이 폴더에서 켠 화면이 아니라서 끄지 않았어요.")
    with open(PIDFILE) as f:
        os.kill(int(f.read()), 15)
    os.remove(PIDFILE)
    print("화면을 껐어요.")


if __name__ == "__main__":
    cmds = {"setup": setup, "sort": sort, "finish": finish, "open": open_page, "stop": stop}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds or (sys.argv[1] == "sort" and len(sys.argv) < 3):
        sys.exit(__doc__)
    cmds[sys.argv[1]](*(sys.argv[2:] if sys.argv[1] == "sort" else []))
