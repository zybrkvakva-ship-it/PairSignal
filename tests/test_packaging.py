from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dockerfile_exists():
    assert (ROOT / "Dockerfile").exists()


def test_docker_compose_exists():
    assert (ROOT / "docker-compose.yml").exists()


def test_streamlit_config_exists():
    assert (ROOT / ".streamlit" / "config.toml").exists()


def test_dockerfile_uses_streamlit_run():
    dockerfile = (ROOT / "Dockerfile").read_text()

    assert "streamlit" in dockerfile
    assert "app.py" in dockerfile
    assert "8501" in dockerfile


def test_docker_compose_mounts_data_volume():
    compose = (ROOT / "docker-compose.yml").read_text()

    assert "./data:/app/data" in compose
