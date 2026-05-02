import pytest

from app.services.template_engine import TemplateEngine
from app.services.sql_validator import SQLValidator


def test_template_engine_loads_template(tmp_path):
    template_dir = tmp_path / "templates"
    template_dir.mkdir()
    (template_dir / "simple.sql").write_text(
        "/*{\"template_id\":\"simple\",\"parameters\":{\"name\":\"str\"}}*/SELECT :name",
        encoding="utf-8",
    )

    engine = TemplateEngine(template_dir)
    template = engine.load_template("simple")
    assert template.template_id == "simple"


def test_template_engine_validates_params(tmp_path):
    template_dir = tmp_path / "templates"
    template_dir.mkdir()
    (template_dir / "simple.sql").write_text(
        "/*{\"template_id\":\"simple\",\"parameters\":{\"name\":\"str\"}}*/SELECT :name",
        encoding="utf-8",
    )

    engine = TemplateEngine(template_dir)
    with pytest.raises(TypeError):
        engine.render("simple", {"name": 123})


def test_sql_validator_blocks_keywords():
    validator = SQLValidator()
    with pytest.raises(ValueError):
        validator.reject_sql_keywords("DROP TABLE")
