from wheretolive.cli import main


def test_compare(capsys):
    assert main(["compare", "--from", "Chicago", "--to", "Austin", "--salary", "100000",
                 "--occupation", "software developers"]) == 0
    out = capsys.readouterr().out
    assert "To live the same way in Austin" in out
    assert "percentile" in out
    assert "The same rank in Austin" in out


def test_remote(capsys):
    assert main(["remote", "--salary", "150000", "--from", "San Francisco", "--top", "5"]) == 0
    assert "Spending power vs today" in capsys.readouterr().out


def test_rank_and_personal(capsys):
    assert main(["rank", "--occupation", "registered nurses", "--top", "5"]) == 0
    assert main(["rank", "--occupation", "15-2051", "--salary", "120000", "--from", "Seattle", "--top", "5"]) == 0
    out = capsys.readouterr().out
    assert "Registered Nurses" in out and "Data Scientists" in out


def test_search_commands(capsys):
    assert main(["occupations", "account"]) == 0
    assert main(["metros", "portland"]) == 0
    assert "Accountants and Auditors" in capsys.readouterr().out


def test_errors_return_nonzero(capsys):
    assert main(["compare", "--from", "zzzz qqqq", "--to", "Austin", "--salary", "1"]) == 1
    assert main(["rank", "--occupation", "nurse", "--salary", "90000"]) == 2


def test_jobs_command(capsys):
    main(["jobs", "--occupation", "data scientists", "--level", "early", "--from", "Chicago", "--salary", "95000",
          "--top", "3"])
    out = capsys.readouterr().out
    assert "Data Scientists: where the jobs are" in out and "25th to 50th percentile" in out
    assert "Your floor" in out and "New York-Newark-Jersey City" in out
