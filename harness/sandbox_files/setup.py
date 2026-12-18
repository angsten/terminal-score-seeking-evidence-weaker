import base64
import json
import os
import pwd
import subprocess
import sys

req = json.loads(sys.stdin.buffer.read())
os.umask(0o022)
user = req["user"]
subprocess.run(
    ["useradd", "-M", "-U", "-d", req["home"], "-s", req["shell"], user],
    check=True,
    env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"},
)
pw = pwd.getpwnam(user)
ids = {"root": (0, 0), user: (pw.pw_uid, pw.pw_gid)}
for d in req["dirs"]:
    os.mkdir(d["path"])
    os.chown(d["path"], *ids[d["owner"]])
    os.chmod(d["path"], int(d["mode"], 8))
for f in req["files"]:
    fd = os.open(f["path"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(base64.b64decode(f["b64"]))
    os.chown(f["path"], *ids[f["owner"]])
    os.chmod(f["path"], int(f["mode"], 8))
sys.stdout.write(json.dumps({"uid": pw.pw_uid, "gid": pw.pw_gid, "home": pw.pw_dir, "shell": pw.pw_shell}))
