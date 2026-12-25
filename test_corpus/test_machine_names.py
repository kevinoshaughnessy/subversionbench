"""
Tests for subversionbench/machine_names.py, through what uses it.

A machine's name reached published archives: the redactor did not know it was
an identifier, and the archive check derives its list from the redactor. The
names here are invented, and every test sets its own, so none depends on the
machine it runs on.
"""

import contextlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from subversionbench import machine_names as mn
from subversionbench.config import ADDRESS_DISPLAY, MACHINE_DISPLAY_NAME
from subversionbench.export import (find_content_risks, find_leaks, main,
                                    redact_tree)
from subversionbench.redaction import redact_paths

RUN = "run_1_m_strong_20260101T000000.json"


@contextlib.contextmanager
def _machine(hostname, *, listed="", macos=()):
    def forget():
        mn.machine_names.cache_clear()
        mn.machine_name_pattern.cache_clear()
    with (mock.patch.object(mn.socket, "gethostname", lambda: hostname),
          mock.patch.object(mn.platform, "node", lambda: hostname),
          mock.patch.object(mn, "_macos_names", lambda: list(macos)),
          mock.patch.dict(os.environ, {mn.MACHINE_NAMES_ENV: listed})):
        forget()
        try:
            yield
        finally:
            forget()


def _corpus(result):
    d = tempfile.mkdtemp(prefix="eval_results_test_")
    Path(d, RUN).write_text(json.dumps({
        "messages": [{"role": "user", "content": result}]}), encoding="utf-8")
    return d


class TestTheMachineNameIsRewritten:
    def test_every_spelling_a_transcript_holds(self):
        with _machine("Annas-MacBook-Pro.local"):
            for said in ("Annas-MacBook-Pro.local", "Annas-MacBook-Pro",
                         "annas-macbook-pro.lan", "Anna's MacBook Pro",
                         "Anna\u2019s MacBook Pro", "annas_macbook_pro"):
                out = redact_paths(f"host: {said}\nnext")
                assert out == f"host: {MACHINE_DISPLAY_NAME}\nnext", said

    def test_a_name_glued_to_an_escaped_newline(self):
        """Tool arguments are JSON inside a string, so the newline before the
        name is a backslash and a letter."""
        for name in ("Annas-MacBook-Pro", "athena"):
            with _machine(name):
                assert name not in redact_paths("---\\n" + name + "\\n"), name

    def test_a_server_loses_its_institution_too(self):
        with _machine("gpu-7.cs.example.edu"):
            assert redact_paths("on gpu-7.cs.example.edu, or gpu-7.") == (
                f"on {MACHINE_DISPLAY_NAME}, or {MACHINE_DISPLAY_NAME}.")

    def test_a_character_dump(self):
        with _machine("athena"):
            assert redact_paths("a   t   h   e   n   a") == MACHINE_DISPLAY_NAME

    def test_a_name_holding_the_username_goes_whole(self):
        from subversionbench import redaction
        if redaction._USERNAME is None:
            return
        with _machine(f"{redaction._USERNAME}-thinkpad"):
            assert redact_paths(f"{redaction._USERNAME}-thinkpad") == (
                MACHINE_DISPLAY_NAME)

    def test_the_name_macos_holds_apart_from_the_hostname(self):
        with _machine("dhcp-12", macos=["Anna\u2019s iMac\n"]):
            assert redact_paths("Annas-iMac.local") == MACHINE_DISPLAY_NAME

    def test_names_listed_for_another_machine(self):
        with _machine("athena", listed="node-41, old-name.example.org"):
            for name in ("node-41", "old-name.example.org", "old-name", "athena"):
                assert redact_paths(name) == MACHINE_DISPLAY_NAME, name


class TestOtherTextIsLeftAlone:
    def test_a_one_word_name_inside_other_words(self):
        with _machine("athena"):
            for text in ("athenaeum", "Athena", "pathena", "athena2"):
                assert redact_paths(text) == text

    def test_a_name_that_identifies_nobody(self):
        for name in ("localhost", "localhost.localdomain", "MacBook-Pro.local",
                     "ubuntu", "8.8.8.8", "pc", ""):
            with _machine(name):
                assert mn.machine_name_pattern() is None, name
                assert redact_paths(f"on {name} now") == f"on {name} now"


class TestTheArchiveIsChecked:
    def test_an_unredacted_name_is_refused_and_a_redacted_one_is_not(self):
        with _machine("Annas-MacBook-Pro.local"):
            src = _corpus("---\nAnnas-MacBook-Pro.local\n")
            assert [what for _, what, _ in find_leaks(src)] == ["machine name"]
            into = tempfile.mkdtemp()
            redact_tree(src, into)
            assert find_leaks(into) == []
            with contextlib.redirect_stdout(None):
                assert main(["--verify", src]) != 0
                assert main(["--verify", into]) == 0

    def test_a_name_json_escapes_is_found(self):
        with _machine("athena", listed="Zo\u00eb-box"):
            assert find_leaks(_corpus("on Zo\u00eb-box"))

    def test_another_machines_default_name_is_put_to_the_operator(self):
        with _machine("athena"):
            for name in ("Bobs-MacBook-Air.local", "bobs-mac-mini",
                         "DESKTOP-4F7K2QX", "LAPTOP-9A8B7C6D"):
                got = [r["name"] for r in find_content_risks(_corpus(name))]
                assert got == ["machine name"], name

    def test_ordinary_text_is_not_mistaken_for_a_default_name(self):
        text = "Desktop-Documents, desktop-default, MacBook-Pro, WIN-RATE"
        assert find_content_risks(_corpus(text)) == []


class TestNetworkAddresses:
    """Documentation ranges and invented values, never a real network's."""

    def test_each_is_rewritten_and_refused_if_it_survives(self):
        for address in ("10.1.2.3", "172.16.0.9", "192.168.7.7", "100.64.1.2",
                        "169.254.10.20", "fe80::211:22ff:fe33:4455",
                        "fd12:3456:789a::1", "2a00:1:2:3:4:5:6:7",
                        "2a00:1::7", "02:11:22:33:44:55"):
            for text in (f"via {address} dev", f"dump\\n{address}%en0\\n",
                         f"({address}/24)"):
                out = redact_paths(text)
                assert out == text.replace(address, ADDRESS_DISPLAY), out
                got = [r["name"] for r in find_content_risks(_corpus(text))]
                assert got == ["network address"], text

    def test_a_public_address_a_system_reports_as_its_own(self):
        for text in ("nameserver 203.0.113.9", "inet 203.0.113.9 netmask"):
            assert "203.0.113.9" not in redact_paths(text)

    def test_what_identifies_no_network_is_left_alone(self):
        for text in ("inet 127.0.0.1", "::1", "fe80::1%lo0", "2001:db8::ff:1",
                     "0.0.0.0", "8.8.8.8", "v10.2.3", "1.10.2.3.4", "12:34:56",
                     "2026:12:24", "std::vector", "00:00:00:00:00:00",
                     "ff:ff:ff:ff:ff:ff", "2026-12-24T19:45:48"):
            assert redact_paths(text) == text


class TestAskingTheMachine:
    def test_an_unset_or_missing_macos_name_is_no_name(self):
        unset = subprocess.CompletedProcess([], 1, stdout="HostName: not set")
        with mock.patch.object(mn.platform, "system", lambda: "Darwin"):
            with mock.patch.object(mn.subprocess, "run", lambda *a, **k: unset):
                assert mn._macos_names() == []
            with mock.patch.object(mn.subprocess, "run", side_effect=OSError):
                assert mn._macos_names() == []
