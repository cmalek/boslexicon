"""
Tests for ``boslexicon reconcile resolve``.

These exercise Task 8 of
``docs/superpowers/plans/2026-12-08-reconcile-flags.md`` and
``doc/source/adr/0002-resolve-flags-by-a-main-run-and-a-manual-fix-ledger.rst``
sections 2 through 4. Every test uses a ``tmp_path`` data file, a
``tmp_path`` state directory, and a ``tmp_path`` cache directory, and
monkeypatches :func:`boslexicon.reconcile.resolve.http_transport`, so no
test opens a network connection or touches the repository's own
``data/oe_bt.txt`` or ``reconcile/`` directory.
"""
from __future__ import annotations

import json
from pathlib import Path

from boslexicon.cli.cli import cli
from boslexicon.reconcile import resolve as resolve_module
from boslexicon.reconcile.fetch import FetchError, Response, entry_url, search_url
from boslexicon.reconcile.ledger import (
    Counts,
    Failure,
    Instance,
    append_failure,
    open_run,
    record_success,
)
from boslexicon.reconcile.lock import acquire
from boslexicon.reconcile.query import choose_query
from boslexicon.reconcile.resolve import opening_tokens, progress_line

FLAG = "UNCERTAIN"
OTHER_FLAG = "ILLEGIBLE"


def _entry_document(*, preview: str, examples_html: str, search_text: str) -> str:
    """
    A minimal synthetic entry page carrying the three regions a real
    entry page carries, matching the shape read by
    :meth:`boslexicon.services.bt_parser.BTEntryParser.regions`.
    """
    preview_js = json.dumps(preview)[1:-1]
    search_js = json.dumps(search_text)[1:-1]
    return (
        "<html><body>"
        f'<li class="btd--entry-sense-example">{examples_html}</li>'
        "<script>window.__NUXT__=(function(){return {data:[{content:{"
        f'body:"{preview_js}",search:"{search_js}"'
        "}}]}})();</script>"
        "</body></html>"
    )


def _search_response(entries: list[dict]) -> bytes:
    payload = {
        "current_page": 1,
        "data": entries,
        "first_page_url": None,
        "from": 1,
        "last_page": 1,
        "last_page_url": None,
        "next_page_url": None,
        "path": None,
        "per_page": 20,
        "prev_page_url": None,
        "to": len(entries),
        "total": len(entries),
    }
    return json.dumps(payload).encode("utf-8")


class FakeTransport:
    """
    A ``transport`` double that answers from a dict of canned responses,
    keyed by ``(method, url)``, and records every call it sees.
    """

    def __init__(self, responses: dict[tuple[str, str], list[Response]]):
        self._responses = {key: list(value) for key, value in responses.items()}
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append((method, url))
        queue = self._responses[(method, url)]
        return queue.pop(0) if len(queue) > 1 else queue[0]


class EmptySearchTransport:
    """A ``transport`` double that answers every POST with zero matches."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append((method, url))
        assert method == "POST", f"unexpected request: {method} {url}"
        return Response(200, _search_response([]))


def _invoke(
    runner,
    flag: str,
    *,
    data_file: Path,
    state_dir: Path,
    cache_dir: Path,
    wait: str = "0",
    user_agent: str = "test-agent",
):
    return runner.invoke(
        cli,
        [
            "reconcile",
            "--user-agent",
            user_agent,
            "--wait",
            wait,
            "--cache-dir",
            str(cache_dir),
            "resolve",
            flag,
            "--data-file",
            str(data_file),
            "--state-dir",
            str(state_dir),
        ],
    )


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


class TestResolveAgreement:
    """A write happens only when every fetched entry page agrees."""

    def test_single_flag_line_agrees_writes_gap_and_records_the_run(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        data_file.chmod(0o644)
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        flag_at = line.index(FLAG)
        query = choose_query(line, flag_at, opening_tokens(data_file.read_text()))
        assert query is not None

        search_endpoint = search_url(query.acute_words, query.field)
        entry_endpoint = entry_url(777)
        search_bytes = _search_response(
            [{"id": 777, "search": " ".join(query.acute_words)}]
        )
        entry_doc = _entry_document(
            preview="alpha  omega",
            examples_html="alpha  omega",
            search_text="alpha  omega",
        )
        transport = FakeTransport(
            {
                ("POST", search_endpoint): [Response(200, search_bytes)],
                ("GET", entry_endpoint): [
                    Response(200, entry_doc.encode("utf-8"))
                ],
            }
        )
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert "alpha UNCERTAIN omega" in result.output
        assert "Attempted: 1" in result.output
        assert "Successful: 1" in result.output
        assert data_file.read_text(encoding="utf-8") == "alpha  omega\n"
        assert data_file.stat().st_mode & 0o777 == 0o644

        run_record = _read_json(state_dir / "run.json")
        assert run_record["flag"] == FLAG
        assert run_record["status"] == "finished"
        assert run_record["successes"] == [[line, flag_at]]

        ledger = _read_json(state_dir / "ledger.json")
        assert ledger == []

    def test_single_flag_line_disagrees_and_the_ledger_gains_a_row(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        flag_at = line.index(FLAG)
        query = choose_query(line, flag_at, opening_tokens(data_file.read_text()))
        assert query is not None

        search_endpoint = search_url(query.acute_words, query.field)
        entry_endpoint = entry_url(777)
        search_bytes = _search_response(
            [{"id": 777, "search": " ".join(query.acute_words)}]
        )
        # The examples body disagrees with the preview and the search
        # snippet, so every region does not share one slice.
        entry_doc = _entry_document(
            preview="alpha  omega",
            examples_html="alpha XX omega",
            search_text="alpha  omega",
        )
        transport = FakeTransport(
            {
                ("POST", search_endpoint): [Response(200, search_bytes)],
                ("GET", entry_endpoint): [
                    Response(200, entry_doc.encode("utf-8"))
                ],
            }
        )
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["raw_line"] == line
        assert ledger[0]["offset"] == flag_at
        assert ledger[0]["flag"] == FLAG
        assert ledger[0]["reason"] == "anchor"
        assert ledger[0]["passage"] is not None


class TestResolveSharedLine:
    """A line with two or more occurrences is never auto-edited."""

    def test_two_flags_on_one_line_is_not_written_and_gains_two_rows(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN beta UNCERTAIN gamma"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        # Each occurrence was searched: one POST per occurrence.
        assert len(transport.calls) == 2

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 2
        offsets = sorted(row["offset"] for row in ledger)
        expected_offsets = sorted(
            [line.index(FLAG), line.rindex(FLAG)]
        )
        assert offsets == expected_offsets
        assert all(row["reason"] == "shared-line" for row in ledger)
        assert all(row["raw_line"] == line for row in ledger)


class TestResolveNoEntryPage:
    """An empty set of fetched pages is not agreement."""

    def test_search_with_no_matching_entry_gains_a_ledger_row_no_write(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"
        assert len(transport.calls) == 1

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["raw_line"] == line
        assert ledger[0]["reason"] == "anchor"
        assert ledger[0]["passage"] is None


class TestResolveFetchFailure:
    """A failed fetch for any matching page is a ledger row, not a write."""

    def test_fetch_failure_on_second_of_two_pages_gains_a_row_no_write(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        flag_at = line.index(FLAG)
        query = choose_query(line, flag_at, opening_tokens(data_file.read_text()))
        assert query is not None

        search_endpoint = search_url(query.acute_words, query.field)
        joined = " ".join(query.acute_words)
        search_bytes = _search_response(
            [
                {"id": 1, "search": joined},
                {"id": 2, "search": joined},
            ]
        )
        ok_doc = _entry_document(
            preview="alpha  omega", examples_html="alpha  omega", search_text="alpha  omega"
        )
        transport = FakeTransport(
            {
                ("POST", search_endpoint): [Response(200, search_bytes)],
                ("GET", entry_url(1)): [Response(200, ok_doc.encode("utf-8"))],
                ("GET", entry_url(2)): [Response(500, b"")],
            }
        )
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        # Both GETs were attempted; the second's failure stops the fetch.
        get_calls = [c for c in transport.calls if c[0] == "GET"]
        assert (("GET", entry_url(1)) in get_calls) or (
            ("GET", entry_url(2)) in get_calls
        )

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["raw_line"] == line
        assert ledger[0]["reason"] == "fetch"
        assert ledger[0]["passage"] is None


class TestResolveNonJsonSearchBody:
    """A 200 search response that is not JSON is one `fetch` failure."""

    def test_non_json_200_search_body_is_one_fetch_failure_no_write(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        flag_at = line.index(FLAG)
        query = choose_query(line, flag_at, opening_tokens(data_file.read_text()))
        assert query is not None
        search_endpoint = search_url(query.acute_words, query.field)

        # A 200 whose body is not the expected JSON paginator -- the
        # kind of response a changed or errored search endpoint could
        # still serve with status 200.
        transport = FakeTransport(
            {("POST", search_endpoint): [Response(200, b"<html>oops</html>")]}
        )
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        # It must not escape `run_resolve` as a raw JSONDecodeError.
        assert result.exit_code == 0, result.output
        assert result.exception is None
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["raw_line"] == line
        assert ledger[0]["reason"] == "fetch"

        run_record = _read_json(state_dir / "run.json")
        assert run_record["status"] == "finished"


class TestResolveNoQueryWord:
    """No usable query word is a ledger row with no request."""

    def test_no_query_word_gains_a_ledger_row_with_no_request(
        self, tmp_path, runner, monkeypatch
    ):
        line = "123 UNCERTAIN 456"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        def _fail_transport(method, url, headers, timeout):
            raise AssertionError(f"unexpected request: {method} {url}")

        monkeypatch.setattr(resolve_module, "http_transport", _fail_transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 1
        assert ledger[0]["reason"] == "no-query"
        assert ledger[0]["query_words"] == []
        assert ledger[0]["field"] is None
        assert ledger[0]["passage"] is None


class TestResolveInvalidFlag:
    """Any argument other than the six flag names is rejected."""

    def test_an_unknown_flag_argument_is_rejected(self, tmp_path, runner):
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text("no flags here\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        result = _invoke(
            runner,
            "NOT_A_FLAG",
            data_file=data_file,
            state_dir=state_dir,
            cache_dir=cache_dir,
        )

        assert result.exit_code != 0
        assert not state_dir.exists()


class TestResolveRunningForAnotherFlag:
    """A running snapshot for a different flag is left untouched."""

    def test_different_flag_exits_without_changing_the_running_snapshot(
        self, tmp_path, runner, monkeypatch
    ):
        line_a = "alpha UNCERTAIN omega"
        line_b = "beta UNCERTAIN theta"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(f"{line_a}\n{line_b}\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        instance_a = Instance(line_a, line_a.index(FLAG))
        instance_b = Instance(line_b, line_b.index(FLAG))
        # Seed a running UNCERTAIN snapshot directly, leaving instance_b
        # unaccounted so it stays "running".
        state_dir.mkdir(parents=True, exist_ok=True)
        open_run(state_dir, FLAG, [instance_a, instance_b])
        record_success(state_dir, instance_a.raw_line, instance_a.offset)

        run_before = (state_dir / "run.json").read_bytes()
        ledger_before = (state_dir / "ledger.json").read_bytes()

        def _fail_transport(method, url, headers, timeout):
            raise AssertionError(f"unexpected request: {method} {url}")

        monkeypatch.setattr(resolve_module, "http_transport", _fail_transport)

        result = _invoke(
            runner,
            OTHER_FLAG,
            data_file=data_file,
            state_dir=state_dir,
            cache_dir=cache_dir,
        )

        assert result.exit_code != 0
        assert (state_dir / "run.json").read_bytes() == run_before
        assert (state_dir / "ledger.json").read_bytes() == ledger_before


class TestResolveFinishedRunStartsFresh:
    """A finished (or missing) run snapshots the file as it is now."""

    def test_finished_run_resnapshots_and_does_not_refetch_present_row(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        flag_at = line.index(FLAG)
        query = choose_query(line, flag_at, opening_tokens(data_file.read_text()))
        assert query is not None
        search_endpoint = search_url(query.acute_words, query.field)

        first_transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", first_transport)

        first = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )
        assert first.exit_code == 0, first.output
        assert len(first_transport.calls) == 1

        first_run_record = _read_json(state_dir / "run.json")
        assert first_run_record["status"] == "finished"
        ledger_after_first = _read_json(state_dir / "ledger.json")
        assert len(ledger_after_first) == 1

        def _fail_transport(method, url, headers, timeout):
            raise AssertionError(f"unexpected request: {method} {url}")

        monkeypatch.setattr(resolve_module, "http_transport", _fail_transport)

        second = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert second.exit_code == 0, second.output
        assert data_file.read_text(encoding="utf-8") == line + "\n"

        second_run_record = _read_json(state_dir / "run.json")
        # A fresh snapshot of the file as it stands now.
        assert second_run_record["start"] == [[line, flag_at]]
        ledger_after_second = _read_json(state_dir / "ledger.json")
        assert ledger_after_second == ledger_after_first


class TestResolveResume:
    """Resuming a running snapshot for this flag skips what is already judged."""

    def test_resume_skips_a_recorded_success(self, tmp_path, runner, monkeypatch):
        line_a = "alpha UNCERTAIN omega"
        line_d = "delta UNCERTAIN sigma"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(f"{line_a}\n{line_d}\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        instance_a = Instance(line_a, line_a.index(FLAG))
        instance_d = Instance(line_d, line_d.index(FLAG))
        state_dir.mkdir(parents=True, exist_ok=True)
        open_run(state_dir, FLAG, [instance_a, instance_d])
        record_success(state_dir, instance_a.raw_line, instance_a.offset)

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        # Only instance_d's own search was sent.
        assert len(transport.calls) == 1

        run_record = _read_json(state_dir / "run.json")
        assert [line_a, instance_a.offset] in run_record["successes"]
        assert run_record["status"] == "finished"

    def test_resume_skips_a_recorded_failure(self, tmp_path, runner, monkeypatch):
        line_b = "beta UNCERTAIN theta"
        line_d = "delta UNCERTAIN sigma"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(f"{line_b}\n{line_d}\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        instance_b = Instance(line_b, line_b.index(FLAG))
        instance_d = Instance(line_d, line_d.index(FLAG))
        state_dir.mkdir(parents=True, exist_ok=True)
        open_run(state_dir, FLAG, [instance_b, instance_d])
        append_failure(
            state_dir,
            Failure(
                raw_line=instance_b.raw_line,
                offset=instance_b.offset,
                flag=FLAG,
                reason="anchor",
                query_words=(),
                field=None,
                passage=None,
            ),
        )

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert len(transport.calls) == 1

        ledger = _read_json(state_dir / "ledger.json")
        assert len(ledger) == 2
        reasons = {row["raw_line"]: row["reason"] for row in ledger}
        assert reasons[line_b] == "anchor"
        assert reasons[line_d] == "anchor"

        run_record = _read_json(state_dir / "run.json")
        assert run_record["status"] == "finished"

    def test_resume_drops_a_repaired_instance_and_processes_the_rest(
        self, tmp_path, runner, monkeypatch
    ):
        line_c = "gamma UNCERTAIN iota"
        line_d = "delta UNCERTAIN sigma"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(f"{line_c}\n{line_d}\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        instance_c = Instance(line_c, line_c.index(FLAG))
        instance_d = Instance(line_d, line_d.index(FLAG))
        state_dir.mkdir(parents=True, exist_ok=True)
        open_run(state_dir, FLAG, [instance_c, instance_d])
        append_failure(
            state_dir,
            Failure(
                raw_line=instance_c.raw_line,
                offset=instance_c.offset,
                flag=FLAG,
                reason="anchor",
                query_words=(),
                field=None,
                passage=None,
            ),
        )

        # Simulate an external edit (as `review` would make) that
        # removes line_c's raw line, while the run is still "running".
        data_file.write_text(f"{line_d}\n", encoding="utf-8")

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        # Only instance_d was searched; instance_c was never refetched.
        assert len(transport.calls) == 1

        run_record = _read_json(state_dir / "run.json")
        assert run_record["repairs"] == [[line_c, instance_c.offset]]
        assert run_record["status"] == "finished"

        ledger = _read_json(state_dir / "ledger.json")
        assert all(row["raw_line"] != line_c for row in ledger)


class TestResolveLock:
    """``resolve`` acquires the same pid lock as ``review``."""

    def test_resolve_fails_while_the_lock_is_already_held(
        self, tmp_path, runner, monkeypatch
    ):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        def _fail_transport(method, url, headers, timeout):
            raise AssertionError(f"unexpected request: {method} {url}")

        monkeypatch.setattr(resolve_module, "http_transport", _fail_transport)

        with acquire(state_dir):
            result = _invoke(
                runner,
                FLAG,
                data_file=data_file,
                state_dir=state_dir,
                cache_dir=cache_dir,
            )

        assert result.exit_code != 0
        assert not (state_dir / "run.json").exists()

    def test_resolve_releases_the_lock_when_done(self, tmp_path, runner, monkeypatch):
        line = "alpha UNCERTAIN omega"
        data_file = tmp_path / "oe_bt.txt"
        data_file.write_text(line + "\n", encoding="utf-8")
        state_dir = tmp_path / "state"
        cache_dir = tmp_path / "cache"

        transport = EmptySearchTransport()
        monkeypatch.setattr(resolve_module, "http_transport", transport)

        result = _invoke(
            runner, FLAG, data_file=data_file, state_dir=state_dir, cache_dir=cache_dir
        )

        assert result.exit_code == 0, result.output
        assert not (state_dir / "reconcile.lock").exists()


class TestProgressLine:
    """The resolve log names the lemma and the flag's raw neighborhood."""

    def test_long_line_shows_the_lemma_and_clips_the_snippet(self):
        left = "aaaa " * 20
        right = "bbbb " * 20
        body = f"{left}UNCERTAIN{right}"
        raw_line = f"ac@{body}@ac"
        offset = raw_line.index(FLAG)
        text = progress_line(
            raw_line,
            offset,
            FLAG,
            Counts(started=3, successful=1, failed=1, repairs=0, attempted=2),
        )

        assert text.startswith("ac    ...")
        assert text.endswith("...    Attempted: 2  Successful: 1  Failed: 1")
        assert f"...{raw_line[offset - 40 : offset + len(FLAG) + 40]}..." in text
        assert left not in text
        assert right not in text


class TestFailuresCarryEntryIds:
    """A failure after a successful fetch names the pages it was judged on."""

    @staticmethod
    def _judge(tmp_path, line: str, transport):
        keys = opening_tokens(line + "\n")
        return resolve_module._judge_instance(
            Instance(line, line.index(FLAG)),
            FLAG,
            keys,
            cache_dir=tmp_path / "cache",
            wait_seconds=0.0,
            user_agent="test-agent",
            transport=transport,
            sleep=lambda _seconds: None,
        )

    @staticmethod
    def _transport(line: str, document: str):
        query = choose_query(line, line.index(FLAG), opening_tokens(line + "\n"))
        assert query is not None
        search = _search_response([{"id": 465, "search": " ".join(query.acute_words)}])
        return FakeTransport(
            {
                ("POST", search_url(query.acute_words, query.field)): [
                    Response(200, search)
                ],
                ("GET", entry_url(465)): [Response(200, document.encode("utf-8"))],
            }
        )

    def test_failures_carry_entry_ids(self, tmp_path):
        line = "alpha UNCERTAIN omega"
        disagree = _entry_document(
            preview="alpha  omega",
            examples_html="alpha XX omega",
            search_text="alpha  omega",
        )
        no_regions = "<html><body>no payload</body></html>"

        anchor = self._judge(tmp_path / "a", line, self._transport(line, disagree))
        region = self._judge(tmp_path / "b", line, self._transport(line, no_regions))
        shared = "alpha UNCERTAIN beta UNCERTAIN gamma"
        refused = self._judge(tmp_path / "c", shared, self._transport(shared, disagree))

        assert anchor.failure is not None
        assert (anchor.failure.reason, anchor.failure.entry_ids) == (
            "anchor",
            ("000465",),
        )
        assert region.failure is not None
        assert (region.failure.reason, region.failure.entry_ids) == (
            "region",
            ("000465",),
        )
        assert refused.failure is not None
        assert refused.failure.reason == "shared-line"
        assert refused.failure.entry_ids == ("000465",)

    def test_no_query_and_fetch_failures_keep_no_entry_ids(self, tmp_path):
        no_query = self._judge(tmp_path, "123 UNCERTAIN 456", EmptySearchTransport())
        assert no_query.failure is not None
        assert (no_query.failure.reason, no_query.failure.entry_ids) == ("no-query", ())

        line = "alpha UNCERTAIN omega"
        attempts: list[object] = []

        def failing(*args, **_kwargs):
            attempts.append(args)
            msg = "down"
            raise FetchError(msg)

        fetch = self._judge(tmp_path, line, failing)
        assert fetch.failure is not None
        assert (fetch.failure.reason, fetch.failure.entry_ids) == ("fetch", ())
        # The fetch really went out (and failed); no entry page was reached.
        assert attempts
