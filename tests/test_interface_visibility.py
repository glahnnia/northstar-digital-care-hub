"""Static interface regression checks for Northstar's light theme and visible controls."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InterfaceContrastTests(unittest.TestCase):
    def test_streamlit_theme_is_explicitly_light(self):
        config = (ROOT / ".streamlit/config.toml").read_text(encoding="utf-8")
        self.assertIn('base = "light"', config)
        self.assertIn('textColor = "#25382E"', config)

    def test_tab_and_widget_label_contrast_rules_exist(self):
        css = (ROOT / "styles/main.css").read_text(encoding="utf-8")
        for selector in (
            '[data-testid="stWidgetLabel"]',
            '[data-testid="stCaptionContainer"]',
            '[data-testid="stTabs"] [role="tab"]',
            '[data-testid="stBaseButton-secondary"]',
            '[data-testid="stBaseButton-primary"]',
        ):
            with self.subTest(selector=selector):
                self.assertIn(selector, css)
        self.assertIn("-webkit-text-fill-color", css)

    def test_sandbox_notice_uses_html_not_unrendered_markdown(self):
        source = (ROOT / "workflow_sandbox_page.py").read_text(encoding="utf-8")
        self.assertIn("Local synthetic <strong>workflow demonstration</strong>", source)
        self.assertNotIn("Local synthetic **workflow demonstration**", source)

    def test_sandbox_token_survives_browser_refresh(self):
        source = (ROOT / "workflow_sandbox_page.py").read_text(encoding="utf-8")
        self.assertIn("st.query_params.get('northstar_sandbox')", source)
        self.assertIn("st.query_params['northstar_sandbox'] = token", source)
        self.assertIn("resume_action_step(db)", source)

    def test_sidebar_no_outdated_phase_label(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("st.sidebar.caption('Phase 4.5", source)


if __name__ == "__main__":
    unittest.main()
