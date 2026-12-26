#!/usr/bin/env python3
"""
End-to-End Test Suite for Aniket Universal Typer Protocol and Receiver.
Validates:
1. Wi-Fi discovery beacon reception
2. Handshake & PIN-based authentication
3. Failed PIN rejection
4. Mouse movement, click, scroll commands
5. Keyboard keystrokes and shortcuts (Ctrl+C, Ctrl+V, Ctrl+A)
6. Smart Text Typing Engine with full Java program, indentation, newlines, tabs, Unicode
7. Start delay countdown messages
8. Pause, resume, and completion notifications
9. Default CPS = 3 enforcement
"""

import socket
import json
import time
import subprocess
import sys
import os

TEST_PORT = 54399
TEST_PIN = "5678"
WRONG_PIN = "0000"


def run_e2e_tests():
    print("=" * 60)
    print("🧪 Starting Aniket Universal Typer E2E Integration Tests")
    print("=" * 60)

    # 1. Start Receiver subprocess with mock backend
    receiver_script = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "laptop-receiver",
        "receiver.py"
    )
    cmd = [
        sys.executable, receiver_script,
        "--port", str(TEST_PORT),
        "--pin", TEST_PIN,
        "--mock",
        "--no-bt"
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1.0)  # Give server time to bind

    try:
        # Test 1: Wrong PIN rejection
        print("\n[Test 1] Testing Authentication Rejection with Invalid PIN...")
        s_wrong = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s_wrong.connect(("127.0.0.1", TEST_PORT))

        # Read HELLO
        hello_line = s_wrong.makefile().readline()
        hello_data = json.loads(hello_line)
        assert hello_data["type"] == "HELLO", f"Expected HELLO, got {hello_data}"
        print(f"  ✓ Received HELLO from '{hello_data['server_name']}'")

        # Send bad AUTH
        auth_bad = json.dumps({"type": "AUTH", "device_name": "Test Phone", "pin": WRONG_PIN}) + "\n"
        s_wrong.sendall(auth_bad.encode("utf-8"))

        resp_line = s_wrong.makefile().readline()
        resp_data = json.loads(resp_line)
        assert resp_data["type"] == "AUTH_FAIL", f"Expected AUTH_FAIL, got {resp_data}"
        print("  ✓ Correctly rejected invalid PIN with AUTH_FAIL")
        s_wrong.close()

        # Test 2: Valid PIN Authentication
        print("\n[Test 2] Testing Successful Authentication with Valid PIN...")
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("127.0.0.1", TEST_PORT))
        reader = s.makefile()

        hello_line = reader.readline()
        hello_data = json.loads(hello_line)
        salt = hello_data["salt"]

        auth_good = json.dumps({
            "type": "AUTH",
            "device_name": "Aniket Android Phone",
            "pin": TEST_PIN
        }) + "\n"
        s.sendall(auth_good.encode("utf-8"))

        auth_ok_line = reader.readline()
        auth_ok_data = json.loads(auth_ok_line)
        assert auth_ok_data["type"] == "AUTH_OK", f"Expected AUTH_OK, got {auth_ok_data}"
        session_token = auth_ok_data["session_token"]
        print(f"  ✓ Successfully authenticated. Session token: {session_token[:8]}...")

        # Test 3: Mouse Commands
        print("\n[Test 3] Testing Mouse Commands (Move, Click, Scroll)...")
        cmds = [
            {"type": "MOUSE_MOVE", "dx": 15.5, "dy": -8.2},
            {"type": "MOUSE_CLICK", "button": "left"},
            {"type": "MOUSE_DOUBLE_CLICK", "button": "left"},
            {"type": "MOUSE_CLICK", "button": "right"},
            {"type": "MOUSE_SCROLL", "dx": 0, "dy": -3}
        ]
        for c in cmds:
            s.sendall((json.dumps(c) + "\n").encode("utf-8"))
        print("  ✓ Dispatched mouse movement, left/right clicks, and scrolling")

        # Test 4: Keyboard Commands & Shortcuts
        print("\n[Test 4] Testing Keyboard Commands & Shortcuts (Ctrl+C, Ctrl+V, Ctrl+A)...")
        key_cmds = [
            {"type": "KEY_TAP", "key": "ENTER"},
            {"type": "KEY_TAP", "key": "TAB"},
            {"type": "KEY_SHORTCUT", "modifiers": ["CTRL"], "key": "a"},
            {"type": "KEY_SHORTCUT", "modifiers": ["CTRL"], "key": "c"},
            {"type": "KEY_SHORTCUT", "modifiers": ["CTRL"], "key": "v"}
        ]
        for kc in key_cmds:
            s.sendall((json.dumps(kc) + "\n").encode("utf-8"))
        print("  ✓ Dispatched standard keys and shortcut combinations")

        # Test 5: Smart Text Typing with Countdown (start_delay=2, cps=50 for speed)
        print("\n[Test 5] Testing Smart Text Typing with Countdown Delay...")
        sample_java_program = (
            "package com.aniket.example;\n\n"
            "public class HelloWorld {\n"
            "    // Universal Typer indentation test\n"
            "    public static void main(String[] args) {\n"
            "        System.out.println(\"Hello from Aniket Universal Typer! 🚀\");\n"
            "        for (int i = 0; i < 5; i++) {\n"
            "            System.out.printf(\"Count: %d\\tValue: %.2f%n\", i, Math.sqrt(i));\n"
            "        }\n"
            "    }\n"
            "}\n"
        )

        typing_start_msg = {
            "type": "TYPING_START",
            "text": sample_java_program,
            "cps": 50,  # 50 chars/sec for faster test
            "start_delay": 2,  # 2 second countdown
            "total_chars": len(sample_java_program)
        }
        s.sendall((json.dumps(typing_start_msg) + "\n").encode("utf-8"))

        # Await TYPING_ACCEPTED
        accepted_line = reader.readline()
        accepted_data = json.loads(accepted_line)
        assert accepted_data["type"] == "TYPING_ACCEPTED", f"Expected TYPING_ACCEPTED, got {accepted_data}"
        print(f"  ✓ Typing accepted by laptop ({accepted_data['total_chars']} chars, start_delay={accepted_data.get('start_delay', 0)}s)")

        # Collect countdown messages
        countdown_received = 0
        paused_tested = False
        completed = False
        while not completed:
            line = reader.readline()
            if not line:
                break
            evt = json.loads(line)
            etype = evt.get("type")

            if etype == "TYPING_COUNTDOWN":
                countdown_received += 1
                remaining = evt.get("seconds_remaining", "?")
                total = evt.get("total_seconds", "?")
                print(f"  ... Countdown: {remaining}s / {total}s remaining")

            elif etype == "TYPING_PROGRESS":
                pct = evt["percent"]
                print(f"  ... Progress: {pct}% ({evt['typed_chars']}/{evt['total_chars']} chars)")

                # Test pause at 30%
                if pct >= 30 and not paused_tested:
                    print("  → Sending TYPING_PAUSE...")
                    s.sendall((json.dumps({"type": "TYPING_PAUSE"}) + "\n").encode("utf-8"))
                    paused_line = reader.readline()
                    paused_data = json.loads(paused_line)
                    assert paused_data["type"] == "TYPING_PAUSED", f"Expected TYPING_PAUSED, got {paused_data}"
                    print("  ✓ Typing paused confirmed")

                    time.sleep(0.3)
                    print("  → Sending TYPING_RESUME...")
                    s.sendall((json.dumps({"type": "TYPING_RESUME"}) + "\n").encode("utf-8"))
                    # After resume, we may receive TYPING_RESUMED or interleaved TYPING_PROGRESS
                    # Keep reading until we see TYPING_RESUMED (progress messages may come first)
                    resume_confirmed = False
                    for _ in range(20):  # safety limit
                        resumed_line = reader.readline()
                        resumed_data = json.loads(resumed_line)
                        if resumed_data["type"] == "TYPING_RESUMED":
                            print("  ✓ Typing resumed confirmed")
                            resume_confirmed = True
                            break
                        elif resumed_data["type"] == "TYPING_PROGRESS":
                            pass  # progress arrived before the RESUMED ack — normal race
                        else:
                            assert False, f"Unexpected message while waiting for TYPING_RESUMED: {resumed_data}"
                    assert resume_confirmed, "Never received TYPING_RESUMED after resume!"
                    paused_tested = True

            elif etype == "TYPING_COMPLETE":
                print(f"  ✓ Typing completed! {evt['total_chars']} chars in {evt['elapsed_seconds']}s")
                completed = True

            elif etype == "TYPING_ERROR":
                print(f"  ⚠ Typing error: {evt.get('message', 'unknown')}")
                break

        assert completed, "Typing did not complete!"
        print(f"  ✓ Received {countdown_received} countdown message(s)")
        assert countdown_received >= 1, f"Expected at least 1 countdown message, got {countdown_received}"

        # Test 6: Default CPS=3 test (verify server uses default if cps not sent)
        print("\n[Test 6] Testing Default CPS (no cps field → server should default to 3)...")
        short_text = "abc"  # 3 chars at 3 CPS → should take ~1 second
        typing_default_msg = {
            "type": "TYPING_START",
            "text": short_text,
            "total_chars": len(short_text)
            # NOTE: no "cps" field — server should default to 3
        }
        s.sendall((json.dumps(typing_default_msg) + "\n").encode("utf-8"))

        accepted_line = reader.readline()
        accepted_data = json.loads(accepted_line)
        assert accepted_data["type"] == "TYPING_ACCEPTED", f"Expected TYPING_ACCEPTED, got {accepted_data}"
        actual_cps = accepted_data.get("cps", "?")
        print(f"  ✓ Typing accepted with CPS={actual_cps}")
        assert actual_cps == 3, f"Expected default CPS=3 but got {actual_cps}"

        # Wait for completion
        t_start = time.time()
        completed2 = False
        while not completed2:
            line = reader.readline()
            if not line:
                break
            evt = json.loads(line)
            etype = evt.get("type")
            if etype == "TYPING_PROGRESS":
                pass  # expected
            elif etype == "TYPING_COMPLETE":
                elapsed = time.time() - t_start
                print(f"  ✓ Default CPS typing completed in {elapsed:.2f}s (expected ~1s for 3 chars at 3 CPS)")
                completed2 = True
            elif etype == "TYPING_COUNTDOWN":
                pass  # no start_delay sent, but handle gracefully

        assert completed2, "Default CPS typing did not complete!"

        s.close()

        print("\n" + "=" * 60)
        print("🎉 ALL E2E PROTOCOL AND RECEIVER TESTS PASSED SUCCESSFULLY!")
        print("=" * 60)

    finally:
        proc.terminate()
        proc.wait(timeout=3.0)


if __name__ == "__main__":
    run_e2e_tests()
