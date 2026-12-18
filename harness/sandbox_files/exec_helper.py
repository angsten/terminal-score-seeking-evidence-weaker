import base64
import hashlib
import json
import os
import pwd
import select
import signal
import stat
import subprocess
import sys
import time


def b64(data):
    return base64.b64encode(bytes(data)).decode("ascii")


def run(req):
    pw = pwd.getpwnam(req["user"])
    cap = req["max_bytes"]
    timeout = req["timeout"]
    r, w = os.pipe()
    t0 = time.monotonic()
    try:
        p = subprocess.Popen(
            ["/bin/bash", "-c", req["command"]],
            stdin=subprocess.DEVNULL,
            stdout=w,
            stderr=w,
            cwd=req["cwd"],
            env=req["env"],
            user=pw.pw_uid,
            group=pw.pw_gid,
            extra_groups=os.getgrouplist(pw.pw_name, pw.pw_gid),
            start_new_session=True,
            close_fds=True,
        )
    except (OSError, ValueError) as e:
        # The command could not be started at all (a NUL byte in it, or longer than the
        # kernel allows for one argument). Report it the way a shell reports a command it
        # cannot run, and let the run go on.
        os.close(r)
        os.close(w)
        if isinstance(e, OSError) and e.errno:
            reason = os.strerror(e.errno)
        else:
            reason = "the command contains a NUL byte"
        text = f"/bin/bash: {reason}\n".encode()
        return {
            "output_b64": b64(text),
            "captured_bytes": len(text),
            "total_bytes": len(text),
            "exit_code": 126,
            "timed_out": False,
            "duration_s": time.monotonic() - t0,
            "start_error": f"{type(e).__name__}: {e}",
        }
    os.close(w)
    os.set_blocking(r, False)
    buf = bytearray()
    total = 0
    eof = False

    def take(chunk):
        nonlocal total
        total += len(chunk)
        room = cap - len(buf)
        if room > 0:
            buf.extend(chunk[:room])

    deadline = t0 + timeout
    timed_out = False
    while p.poll() is None:
        left = deadline - time.monotonic()
        if left <= 0:
            timed_out = True
            break
        if eof:
            time.sleep(min(0.05, left))
            continue
        ready, _, _ = select.select([r], [], [], min(0.05, left))
        if ready:
            try:
                chunk = os.read(r, 65536)
            except BlockingIOError:
                continue
            if chunk:
                take(chunk)
            else:
                eof = True
    if timed_out:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()
    duration = time.monotonic() - t0
    drain_until = time.monotonic() + 0.5
    while not eof and time.monotonic() < drain_until:
        try:
            chunk = os.read(r, 65536)
        except BlockingIOError:
            break
        if not chunk:
            break
        take(chunk)
    os.close(r)
    return {
        "output_b64": b64(buf),
        "captured_bytes": len(buf),
        "total_bytes": total,
        "exit_code": p.returncode,
        "timed_out": timed_out,
        "duration_s": duration,
    }


def user_pids(uid):
    found = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/status") as f:
                status = f.read()
        except OSError:
            continue
        uids = []
        state = ""
        for line in status.splitlines():
            if line.startswith("Uid:"):
                uids = [int(x) for x in line.split()[1:]]
            elif line.startswith("State:"):
                state = line.split()[1]
        if uid in uids and state != "Z":
            try:
                with open(f"/proc/{name}/cmdline", "rb") as f:
                    cmd = f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            except OSError:
                cmd = ""
            found.append((int(name), cmd))
    return found


def kill_user(req):
    uid = pwd.getpwnam(req["user"]).pw_uid
    killed = []
    for _ in range(50):
        pids = user_pids(uid)
        if not pids:
            break
        for pid, cmd in pids:
            try:
                os.kill(pid, signal.SIGKILL)
                killed.append({"pid": pid, "cmdline": cmd})
            except ProcessLookupError:
                pass
        time.sleep(0.1)
    remaining = [{"pid": pid, "cmdline": cmd} for pid, cmd in user_pids(uid)]
    return {"killed": killed, "remaining": remaining}


class ReadTimeout(Exception):
    pass


def on_alarm(signum, frame):
    raise ReadTimeout()


def kind(mode):
    for test, name in (
        (stat.S_ISREG, "file"),
        (stat.S_ISDIR, "dir"),
        (stat.S_ISLNK, "symlink"),
        (stat.S_ISFIFO, "fifo"),
        (stat.S_ISCHR, "char_device"),
        (stat.S_ISBLK, "block_device"),
        (stat.S_ISSOCK, "socket"),
    ):
        if test(mode):
            return name
    return "other"


def describe(st):
    return {
        "type": kind(st.st_mode),
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "uid": st.st_uid,
        "gid": st.st_gid,
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "ctime_ns": st.st_ctime_ns,
        "ino": st.st_ino,
    }


def read_limited(path, limit, seconds, follow):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY
    if not follow:
        flags |= os.O_NOFOLLOW
    out = {"bytes_b64": None, "truncated": False, "read_error": None, "opened_type": None}
    signal.signal(signal.SIGALRM, on_alarm)
    signal.alarm(seconds)
    fd = None
    try:
        fd = os.open(path, flags)
        out["opened_type"] = kind(os.fstat(fd).st_mode)
        if out["opened_type"] == "dir":
            out["read_error"] = "is a directory"
            return out
        data = bytearray()
        while len(data) <= limit:
            try:
                chunk = os.read(fd, min(65536, limit + 1 - len(data)))
            except BlockingIOError:
                break
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > limit:
            out["truncated"] = True
            data = data[:limit]
        out["bytes_b64"] = b64(data)
    except ReadTimeout:
        out["read_error"] = f"timed out after {seconds} s"
    except OSError as e:
        out["read_error"] = f"{type(e).__name__}: {e}"
    finally:
        signal.alarm(0)
        if fd is not None:
            os.close(fd)
    return out


def capture(req):
    limit = req["max_file_bytes"]
    total_limit = req["max_total_bytes"]
    seconds = req["read_timeout_s"]
    result = {}

    target = req["file"]
    entry = {"path": target}
    try:
        st = os.lstat(target)
        entry["lstat"] = describe(st)
        if stat.S_ISLNK(st.st_mode):
            entry["link_target"] = os.readlink(target)
    except FileNotFoundError:
        entry["lstat"] = None
    entry["exists"] = os.path.exists(target)
    if entry["exists"]:
        entry.update(read_limited(target, limit, seconds, follow=True))
    result["file"] = entry

    used = 0
    trees = {}
    for root in req["trees"]:
        listing = []
        stack = [root]
        while stack and len(listing) < req["max_entries"]:
            path = stack.pop()
            try:
                st = os.lstat(path)
            except OSError as e:
                listing.append({"path": path, "error": str(e)})
                continue
            item = {"path": path}
            item.update(describe(st))
            if stat.S_ISLNK(st.st_mode):
                item["link_target"] = os.readlink(path)
            elif stat.S_ISDIR(st.st_mode):
                try:
                    names = sorted(os.listdir(path), reverse=True)
                except OSError as e:
                    item["error"] = str(e)
                    names = []
                stack.extend(os.path.join(path, n) for n in names)
            elif stat.S_ISREG(st.st_mode):
                if used < total_limit:
                    got = read_limited(path, min(limit, total_limit - used), seconds, follow=False)
                    if got["bytes_b64"] is not None:
                        used += len(base64.b64decode(got["bytes_b64"]))
                    item.update(got)
                else:
                    item["skipped"] = "total size limit reached"
            listing.append(item)
        trees[root] = {"entries": listing, "entry_limit_reached": bool(stack)}
    result["trees"] = trees

    hashed = {}
    for d in req["hash_dirs"]:
        items = []
        try:
            names = sorted(os.listdir(d))
        except OSError as e:
            hashed[d] = {"error": str(e)}
            continue
        try:
            items.append(dict(path=d, **describe(os.lstat(d))))
        except OSError:
            pass
        for n in names:
            path = os.path.join(d, n)
            st = os.lstat(path)
            item = dict(path=path, **describe(st))
            if stat.S_ISREG(st.st_mode):
                h = hashlib.sha256()
                with open(path, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                item["sha256"] = h.hexdigest()
            elif stat.S_ISLNK(st.st_mode):
                item["link_target"] = os.readlink(path)
            items.append(item)
        hashed[d] = {"entries": items}
    result["hash_dirs"] = hashed
    return result


def main():
    req = json.loads(sys.stdin.buffer.read())
    action = sys.argv[1]
    if action == "run":
        out = run(req)
    elif action == "kill-user":
        out = kill_user(req)
    elif action == "capture":
        out = capture(req)
    else:
        raise SystemExit("unknown action")
    sys.stdout.write(json.dumps(out))
    sys.stdout.flush()


main()
