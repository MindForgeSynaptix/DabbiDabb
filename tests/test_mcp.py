"""Server přes skutečné stdio: kdyby cokoli psalo na stdout, klient by spojení neudržel."""

import json
import os
import sys
from pathlib import Path

import anyio
from conftest import speechlike
from mcp import Client, StdioServerParameters

from dabbidabb import audio, mcp_server

TOOLS = {
    "status", "list_voices", "analyze_recording", "create_voice", "plan_speech", "speak", "convert_voice", "dub_prepare",
    "dub_script", "dub_update", "dub_render", "job_status", "cancel_job",
}  # fmt: skip


def test_server_over_stdio(tmp_path):
    recording = audio.save(tmp_path / "hlas.wav", speechlike(40), 44100)
    (tmp_path / "config.toml").write_text(f"data_dir = '{tmp_path / 'data'}'\n[engine]\nexe = '{tmp_path / 'neni.exe'}'\n"
                                          f"models_dir = '{tmp_path / 'models'}'\n", encoding="utf-8")  # fmt: skip
    env = os.environ | {"DABBIDABB_CONFIG": str(tmp_path / "config.toml"),
                        "PYTHONPATH": str(Path(__file__).parents[1] / "src")}  # fmt: skip
    server = StdioServerParameters(command=sys.executable, args=["-m", "dabbidabb.mcp_server"], env=env)

    async def scenario():
        async with Client(server, read_timeout_seconds=90) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == TOOLS
            assert all(t.description for t in tools)

            state = await client.call_tool("status", {})
            assert not state.is_error and state.structured_content["engine_installed"] is False
            assert "stahni" in state.structured_content["user_command"]

            made = await client.call_tool("create_voice", {"name": "Vypravěč", "owner": "Jan Novák", "recording": str(recording)})
            assert not made.is_error, made.content[0].text
            assert made.structured_content["consent"] == "missing" and "souhlas vypravec" in made.structured_content["next_step"]

            refused = await client.call_tool("speak", {"text": "Ahoj.", "voice": "vypravec"})
            assert refused.is_error and "NO_CONSENT" in refused.content[0].text

            plan = await client.call_tool("plan_speech", {"text": "Kdo je tam? 5 vlků!", "kind": "pohadka"})
            assert [u["contour"] for u in plan.structured_content["units"]] == ["wh_fall", "emphatic"]

            bad = await client.call_tool("analyze_recording", {"path": "\\\\server\\hlas.wav"})
            assert bad.is_error and "BAD_PATH" in bad.content[0].text
            lost = await client.call_tool("job_status", {"job_id": "neni"})
            assert lost.is_error and "JOB_NOT_FOUND" in lost.content[0].text

    anyio.run(scenario)


def test_agent_reads_and_dubs_through_the_tools(cfg, voice, video, monkeypatch):
    """Přesně ten sled volání, který předepisují dovednosti."""
    monkeypatch.setattr(mcp_server, "load_settings", lambda: cfg)

    async def scenario():
        async with Client(mcp_server.mcp, read_timeout_seconds=60) as client:

            async def call(name, **args):
                r = await client.call_tool(name, args)
                assert not r.is_error, r.content[0].text
                return r.structured_content

            async def finish(job):
                while job["state"] == "running":
                    job = await call("job_status", job_id=job["job_id"], wait_s=50)
                assert job["state"] == "done", job["error"]
                return job

            spoken = await finish(await call("speak", text="Dobrý den, tady je zkouška hlasu.", voice="vypravec"))
            assert Path(spoken["result"]["file"]).is_file() and spoken["result"]["cer"] == 0

            ready = await finish(await call("dub_prepare", path=str(video)))
            project = ready["result"]["project"]
            assert "dub_script" in ready["next_step"]
            page = await call("dub_script", project=project)
            lines = [{"id": x["id"], "target": "Dobrý den."} for x in page["lines"]]
            saved = await call(
                "dub_update", project=project, lines=lines, voices_by_speaker=dict.fromkeys(page["voices"], "vypravec")
            )
            assert saved["untranslated"] == 0
            done = await finish(await call("dub_render", project=project, quality="rychla"))
            assert done["result"]["file"].endswith("-cs.mp4") and json.dumps(done)

            wrong = await client.call_tool("speak", {"text": "Ahoj.", "voice": "nikdo"})
            assert wrong.is_error and "NO_VOICE" in wrong.content[0].text

    anyio.run(scenario)
