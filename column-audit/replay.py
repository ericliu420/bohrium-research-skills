"""Run a reference, no-answer check or custom answer in isolated local containers."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
EXPECTED = 0.869428732236


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    parser = ArgumentParser()
    parser.add_argument("--image", default="column-replay:local")
    test = parser.add_mutually_exclusive_group()
    test.add_argument("--empty", action="store_true")
    test.add_argument("--answer", type=Path)
    args = parser.parse_args()
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf8").splitlines():
        expected, name = line.split("  ", 1)
        path = ROOT / name
        require(path.resolve().is_relative_to(ROOT) and not path.is_symlink() and
                hashlib.sha256(path.read_bytes()).hexdigest() == expected, "Changed file " + name)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "output"
        log = Path(tmp) / "verifier"
        out.mkdir()
        log.mkdir()

        def run(verify):
            cmd = ["docker", "run", "--rm", "--pull=never", "--network=none", "--cpus=1",
                   "--memory=2g", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "-e", "OMP_NUM_THREADS=1", "-e", "OPENBLAS_NUM_THREADS=1",
                   "-e", "MKL_NUM_THREADS=1", "--entrypoint", "bash"]
            def bind(src, target, readonly=True):
                spec = "type=bind,src=" + str(src.resolve()) + ",dst=" + target
                cmd.extend(["--mount", spec + (",readonly" if readonly else "")])
            bind(ROOT / "environment/data", "/app/data")
            bind(out, "/app/output", verify)
            if verify:
                bind(ROOT / "tests", "/tests")
                bind(log, "/logs/verifier", False)
                script = "test ! -e /solution && bash /tests/test.sh"
            else:
                bind(ROOT / "solution", "/solution")
                script = "test ! -e /tests && bash /solution/solve.sh"
            subprocess.run(cmd + [args.image, "-c", script], check=True)

        if args.answer:
            require(args.answer.is_file() and args.answer.stat().st_size <= 1048576, "Answer file size")
            (out / "answer.json").write_bytes(args.answer.read_bytes())
        elif not args.empty:
            run(False)
        run(True)
        reward = float((log / "reward.txt").read_text())
        diag = json.loads((log / "diagnostics.json").read_bytes())
        require(0 <= reward <= 1 and diag["scientific_score_valid"] and not diag["grader_fault"],
                "Invalid verifier result")
        print(json.dumps({"reward": reward, "diagnostics": diag}, ensure_ascii=False, indent=2))
        if not args.answer:
            require(abs(reward - (0. if args.empty else EXPECTED)) < 1e-8, "Unexpected replay reward")


if __name__ == "__main__":
    main()
