"""Dedicated Medium profile. Login is manual; reading never clicks/submits."""

import argparse
import shutil
import subprocess

from .storage import PROFILE, PRIVATE, private_dir, utcnow, write_json


def launch_context(playwright, *, headed=False):
    private_dir(PROFILE.parent)
    private_dir(PROFILE)
    return playwright.chromium.launch_persistent_context(
        str(PROFILE.resolve()), channel="chrome", headless=not headed,
        chromium_sandbox=True, accept_downloads=False,
        service_workers="block",
        viewport={"width": 1280, "height": 900},
    )


def login():
    # Ordinary Chrome for interactive Google sign-in, with no automation driver.
    # The reading driver later reuses this explicitly dedicated profile.
    private_dir(PROFILE.parent)
    private_dir(PROFILE)
    executable = shutil.which("google-chrome")
    if executable is None:
        raise RuntimeError("Google Chrome is required for the dedicated Medium profile.")
    process = subprocess.Popen([
        executable, "--user-data-dir=" + str(PROFILE.resolve()),
        "--no-first-run", "--no-default-browser-check", "https://medium.com/m/signin",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("MEDIUM_LOGIN_READY: Choose Sign in with Google in ordinary Chrome, then close the dedicated window. No password or cookie is printed or exported.", flush=True)
    code = process.wait()
    write_json(PRIVATE / "phase2/medium-login.json", {
        "closed_at": utcnow(), "profile": "browser-profiles/medium",
        "status": "window_closed_access_not_yet_verified", "browser_exit_code": code,
        "note": "Closing the window is not proof of a signed-in or paid membership session. Verify article access separately.",
    })
    print("MEDIUM_LOGIN_CLOSED: profile retained; article-access verification is still required.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["login"])
    parser.parse_args()
    login()


if __name__ == "__main__":
    main()
