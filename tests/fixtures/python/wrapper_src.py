import subprocess


def run() -> None:
    subprocess.run(["ls"], check=False)
