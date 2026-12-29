import json

import pytest

from obo import semantics


def titles(ext, source, symbol=None):
    result = semantics.analyse("example." + ext, source, symbol=symbol)
    assert not result["gap"], result
    assert all(
        r["view"] in semantics.VIEWS and r["evidence"] in {"Inferred", "Declared", "Unknown"}
        for r in result["rows"]
    )
    assert "private" not in json.dumps(result).lower()
    return {r["title"] for r in result["rows"]}


@pytest.mark.parametrize(
    ("ext", "source", "expected"),
    [
        (
            "py",
            "@private_decorator\nasync def private_run(x,*args):\n    try:\n        if len(x)>1: return await private_run(x[1:])\n    except Exception: raise\n    finally: cleanup()",
            {
                "Dynamic values",
                "Variable inputs",
                "Decorator",
                "Possible recursion",
                "If the count exceeds 1",
                "Await",
                "Cleanup",
                "Raise failure",
            },
        ),
        (
            "ts",
            "class A { @privateWrapper() async private_run<T>(a:any,...rest:T[]) {if(a) return await this.private_run(a); else throw new Error();} }",
            {
                "Unchecked type",
                "Variable inputs",
                "Generic operation",
                "Decorator",
                "Asynchronous operation",
                "Await",
                "Possible recursion",
                "Otherwise",
            },
        ),
        (
            "js",
            "const private_run = async () => await Promise.all([]);",
            {"Dynamic values", "Await", "Coordinate tasks"},
        ),
        (
            "rs",
            "#[requires(true)] async fn private_run<'a,T: Send>(x:&'a mut T,y: &dyn Foo, z: Vec<i32>) -> Result<i32,E>{ let f = move || x; agent.run().await?; assert!(true); Ok(1) }",
            {
                "Contract",
                "Borrow lifetime",
                "Exclusive borrow",
                "Shared borrow",
                "Type requirements",
                "Receive by value",
                "Capture by value",
                "Await",
                "Propagate failure",
                "Dynamic dispatch",
            },
        ),
        (
            "cpp",
            "template<typename... Args> requires Good<Args...> auto private_run(Args... xs) { static_assert(sizeof...(xs)>0); return (xs + ...); }",
            {"Parameter pack", "Type requirements", "Build-time check", "Combine a parameter pack"},
        ),
        (
            "hs",
            "private_run :: Eq a => [a] -> Bool\nprivate_run [] = True\nprivate_run (x:xs) | x == x = private_run xs\n           | otherwise = False\n",
            {
                "Lazy evaluation",
                "Type requirements",
                "Pattern case",
                "Guarded case",
                "Possible recursion",
            },
        ),
        (
            "go",
            "package main\nfunc private_run(a int){ go agent.run(a); defer clean(); select {case x:= <-c: return} }",
            {"Start concurrent work", "Defer cleanup", "Select a ready channel"},
        ),
        (
            "java",
            "class A {public synchronized void private_run(){try{agent.run();}catch(Exception e){throw e;}}}",
            {"Exclusive access", "Handle failure", "Raise failure", "Request an agent response"},
        ),
        (
            "rb",
            "def private_run(*args)\n  agent.run(args)\nrescue\n retry\nensure\n clean\nend",
            {"Retry", "Cleanup", "Variable inputs", "Request an agent response"},
        ),
        (
            "sh",
            'private_run() { codex exec "$1" | cat; }',
            {"Pipeline", "Request an agent response"},
        ),
        (
            "ps1",
            "function private_run {\n if ($a) { codex exec task }\n}\n",
            {"If", "Request an agent response"},
        ),
    ],
)
def test_language_mechanisms(ext, source, expected):
    assert expected <= titles(ext, source, "private_run")


def test_scoped_analysis_ignores_strings_comments_and_unrelated_operations():
    source = """def private_run():
    # await private_run()
    return "private_run()"

async def other():
    await agent.run()
"""
    assert titles("py", source, "private_run") == {"Dynamic values", "Return"}
    result = titles("java", "class A { void run(){agent.run();} }", "run")
    assert "Possible recursion" not in result
    assert "Request an agent response" in result


def test_unresolved_operations_and_bounded_output():
    for path, source in [
        ("x.unknown", "secret"),
        ("x.py", "def bad("),
        ("x.py", "def run(): pass\ndef run(): pass"),
        ("x.py", " " * 512001),
    ]:
        result = semantics.analyse(path, source, symbol="run")
        assert result["gap"] and not result["rows"]
    result = semantics.analyse("x.py", "x()\n" * 600)
    assert len(result["rows"]) == semantics.LIMIT and result["gap"]
    assert result["rows"][-1]["evidence"] == "Unknown"


def test_registered_languages_link_to_authored_steps(workspace):
    path = workspace.project / "harnesses" / "local.md"
    path.parent.mkdir()
    path.write_text(
        "~~~mermaid\ngraph TD\na[Collect] --> b[Check]\n%% code a ../private.rs#execute\n%% code b ../private.hs#verify\n~~~\n"
    )
    runner = workspace.project / "private.rs"
    runner.write_text("fn execute(value:&mut String){value.clear();}")
    validator = workspace.project / "private.hs"
    validator.write_text("verify [] = True\nverify (_:xs) = verify xs\n")
    app = workspace.app
    for file in (runner, validator):
        app.register_harness(file)
    item = next(i for i in app.agent_configuration()["items"] if i["absolute"] == str(path))
    detail = app.configuration_detail(item["id"])
    assert "private." not in str(detail) and not detail["source"]
    a, b = detail["diagram"]["nodes"]
    assert "Exclusive borrow" in str(app.harness_step(a["step"], []))
    assert "Possible recursion" in str(app.harness_step(b["step"], []))
    assert not workspace.calls


def test_implicit_rules_and_gaps():
    result = titles(
        "py", "def private_run(items=[]):\n if items and len(items): return items", "private_run"
    )
    assert {"Shared default", "Conditional evaluation"} <= result
    result = titles(
        "ts", "function private_run(x?: string) { return x?.trim() ?? '' }", "private_run"
    )
    assert {"Skip absent values", "Conditional evaluation", "Optional input"} <= result
