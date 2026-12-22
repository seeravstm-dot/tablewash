import json

from tablewash.cli import EXIT_ERROR, EXIT_OK, EXIT_WARN, main


def write(tmp_path, name, data: bytes):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_default_output_file(tmp_path):
    src = write(tmp_path, "sales.csv", "Дата;Сумма\n01.02.2024;1 000,50\n".encode("cp1251"))
    assert main([str(src), "-q"]) == EXIT_OK
    out = (tmp_path / "sales.clean.csv").read_text(encoding="utf-8")
    assert out == "дата,сумма\n2024-02-01,1000.5\n"


def test_json_output_by_extension(tmp_path):
    src = write(tmp_path, "a.csv", b"id,ok\n1,yes\n2,no\n")
    target = tmp_path / "a.json"
    assert main([str(src), "-o", str(target), "-q"]) == EXIT_OK
    assert json.loads(target.read_text(encoding="utf-8")) == [{"id": 1, "ok": True}, {"id": 2, "ok": False}]


def test_check_mode_exit_codes(tmp_path):
    clean = write(tmp_path, "clean.csv", b"a,b\n1,2\n")
    ambiguous = write(tmp_path, "amb.csv", b"when,x\n03/04/2024,1\n05/06/2024,2\n")
    assert main([str(clean), "--check", "-q"]) == EXIT_OK
    assert main([str(ambiguous), "--check", "-q"]) == EXIT_WARN
    assert not (tmp_path / "clean.clean.csv").exists()


def test_report_json(tmp_path):
    src = write(tmp_path, "r.csv", b"a;b\n1,5;x\n")
    rep = tmp_path / "report.json"
    main([str(src), "--dry-run", "-q", "--report-json", str(rep)])
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["delimiter"] == "semicolon"
    assert data["columns"][0]["type"] == "number"


def test_missing_file(tmp_path):
    assert main([str(tmp_path / "nope.csv"), "-q"]) == EXIT_ERROR


def test_forced_day_first(tmp_path):
    src = write(tmp_path, "d.csv", b"when\n03/04/2024\n05/06/2024\n")
    main([str(src), "--month-first", "-q"])
    assert (tmp_path / "d.clean.csv").read_text(encoding="utf-8").splitlines()[1] == "2024-03-04"


def test_report_is_printed(tmp_path, capsys):
    src = write(tmp_path, "p.csv", b"a,b\n1,2\n")
    main([str(src), "--dry-run"])
    err = capsys.readouterr().err
    assert "tablewash" in err and "detected" in err
