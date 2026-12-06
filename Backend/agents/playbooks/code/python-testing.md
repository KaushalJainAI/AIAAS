## Python testing

How to test Python in whatever repository you are working in.

- Find the project's own conventions first and follow them: the runner and its
  config (`pytest.ini`, `pyproject.toml [tool.pytest]`, `setup.cfg`, `tox.ini`,
  `manage.py test`), where tests live, and how they are named. The CI file and
  the README name the real command; use it.
- Run the narrowest command that covers your change first
  (`pytest path/to/test_file.py::test_name -q`), then the surrounding module.
- Lint and type-check with what the repo configures (`ruff`, `flake8`, `mypy`,
  `pyright`); never introduce a new tool.
- Test behaviour through public functions, one behaviour per test, named for
  it. Use `pytest.mark.parametrize` for input tables and `pytest.raises` for
  errors.
- Deterministic only: no real network (mock the client at the boundary), no
  `time.sleep`, frozen time, seeded randomness, `tmp_path` for files.
- Use the repo's existing fixtures and factories before writing new ones.
