# Workflow

The environment variable `DEPS_IMAGE` contains the Docker image with all dependencies pre-installed.
**All project code and tests MUST run inside this container:**

```bash
docker run --rm -v "$(pwd):/repo" -w /repo "$DEPS_IMAGE" python3 -m pytest tests/test_escape.py::test_proxy[markupsafe._native] tests/test_escape.py::test_proxy[markupsafe._speedups] tests/test_markupsafe.py::test_adding[markupsafe._native] tests/test_markupsafe.py::test_adding[markupsafe._speedups] tests/test_markupsafe.py::test_complex_custom_formatting[markupsafe._native] tests/test_markupsafe.py::test_complex_custom_formatting[markupsafe._speedups] tests/test_markupsafe.py::test_custom_formatting[markupsafe._native] tests/test_markupsafe.py::test_custom_formatting[markupsafe._speedups] tests/test_markupsafe.py::test_format[markupsafe._native] tests/test_markupsafe.py::test_format[markupsafe._speedups] -xvs
```

Do NOT `pip install` on the host — the container already has everything.
Make sure all tests passed after making changes.
