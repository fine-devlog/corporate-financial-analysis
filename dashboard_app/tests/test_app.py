"""analysis02.py（Streamlitアプリ）のテスト。Supabase は偽物に差し替える。"""
import types
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "analysis02.py")
USER = types.SimpleNamespace(email="test@example.com", app_metadata={})
VIEWER = types.SimpleNamespace(email="viewer@example.com", app_metadata={"role": "viewer"})
INSERTS = []  # FakeQuery.insert で書き込まれた (テーブル名, 中身)
QUIZ_ROWS = []  # quiz_answers の中身（解いた記録）


def edinet_row(i, name, code, income, margin, growth):
    return {
        "id": i, "company_name": name, "sec_code": code, "source": "edinet", "edinet_code": f"E{i:05d}",
        "period_end": "2026-03-31", "income": income, "age": 41.0, "operating_margin": margin,
        "revenue_growth": growth, "operating_profit_growth": None, "avg_tenure": 15.0, "operating_cf_margin": 10.0,
        "overseas_ratio": None, "founding_year": None, "next_year_growth_forecast": None, "segment_concentration": None,
    }


COMPANIES = [
    edinet_row(1, "トヨタ自動車株式会社", "7203", 900, 10.0, -2.0),
    edinet_row(2, "本田技研工業株式会社", "7267", 850, 6.0, -3.0),
    edinet_row(3, "株式会社デンソー", "6902", 800, 5.0, -1.0),
    edinet_row(4, "スズキ株式会社", "7269", 700, 8.0, 500.0),  # 外れ値
    edinet_row(5, "トヨタ紡織株式会社", "3116", 650, 3.0, -2.5),
    {"id": 99, "company_name": "手入力社", "source": "user", "income": 5000},  # 業界基準には使わない
    {**edinet_row(5062, "株式会社野村総合研究所", "4307", 1200, 15.0, 5.0), "industry": "2.IT・ソフト・SI",
     "industries": ["2.IT・ソフト・SI"]},
    {**edinet_row(6, "東海ガス通信株式会社", "9999", 600, 4.0, 1.0),
     "industry": "11.エネルギー・資源", "industries": ["11.エネルギー・資源", "9.輸送用機器"],
     "industry_shares": {"9.輸送用機器": 0.35}},  # 兼業で表示される会社
]
TEXTS = {"doc_id": "S100TEST", "period_end": "2026-03-31", "business_description": "自動車を作る。",
         "management_policy": None, "business_risks": "為替リスク。"}


DEFAULT_INDUSTRY = "9.輸送用機器"  # industry を持たないテスト用の行はこの業界とみなす


def industries_of(row):
    return row.get("industries") or [row.get("industry", DEFAULT_INDUSTRY)]


class FakeQuery:
    """Supabase の問い合わせの偽物。業界・EDINETコードでの絞り込みは本物と同じように効かせる。"""

    def __init__(self, table, fail):
        self.table, self.fail, self.rng, self.filters = table, fail, (0, 999), []

    def __getattr__(self, _):
        return lambda *a, **k: self

    def insert(self, payload):
        INSERTS.append((self.table, payload))
        return self

    def range(self, a, b):
        self.rng = (a, b)
        return self

    def contains(self, column, values):
        self.filters.append(lambda r: all(v in industries_of(r) for v in values))
        return self

    def eq(self, column, value):
        if column == "industry":
            self.filters.append(lambda r: r.get("industry", DEFAULT_INDUSTRY) == value)
        return self

    def in_(self, column, values):
        self.filters.append(lambda r: r.get(column) in values)
        return self

    def execute(self):
        if self.fail:
            raise ConnectionError("DB down")
        data = (COMPANIES if self.table == "companies" else [TEXTS] if self.table == "company_texts"
                else list(QUIZ_ROWS) if self.table == "quiz_answers" else [])
        data = [r for r in data if all(f(r) for f in self.filters)]
        return types.SimpleNamespace(data=data[self.rng[0]: self.rng[1] + 1])


NAME_TABLE = pd.DataFrame({
    "edinet_code": ["E00001", "E00002", "E00003", "E00004", "E00005", "E05062"],
    "name": ["トヨタ自動車株式会社", "本田技研工業株式会社", "株式会社デンソー", "スズキ株式会社",
             "トヨタ紡織株式会社", "株式会社野村総合研究所"],
    "name_en": ["TOYOTA MOTOR CORPORATION", "HONDA MOTOR CO.,LTD.", "DENSO CORPORATION",
                "SUZUKI MOTOR CORPORATION", "TOYOTA BOSHOKU CORPORATION", "Nomura Research Institute,Ltd."],
    "name_kana": ["トヨタジドウシャカブシキカイシャ", "ホンダギケンコウギョウカブシキガイシャ", "カブシキガイシャデンソー",
                  "スズキカブシキガイシャ", "トヨタボウショクカブシキガイシャ", "カブシキガイシャノムラソウゴウケンキュウショ"],
    "sec_code": ["7203", "7267", "6902", "7269", "3116", "4307"],
})


@pytest.fixture(autouse=True)
def fake_name_table(monkeypatch):
    import company_names
    monkeypatch.setattr(company_names, "load_name_table", lambda path=None: NAME_TABLE)


@pytest.fixture
def make_app(monkeypatch):
    def _make(page, db_fail=False, secrets=None, user=USER, **state):
        import supabase

        INSERTS.clear()
        QUIZ_ROWS.clear()

        monkeypatch.setattr(supabase, "create_client",
                            lambda *a, **k: types.SimpleNamespace(table=lambda n: FakeQuery(n, db_fail)))
        at = AppTest.from_file(APP, default_timeout=60)
        at.secrets["SUPABASE_URL"] = "https://example.supabase.co"
        at.secrets["SUPABASE_KEY"] = "sb_publishable_test"
        for k, v in (secrets or {}).items():
            at.secrets[k] = v
        at.session_state["auth_user"] = user
        at.session_state["page"] = page
        for k, v in state.items():
            at.session_state[k] = v
        return at.run()

    return _make


def click(at, label):
    return next(b for b in at.button if b.label == label).click().run()


def test_login_page_without_session():
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["SUPABASE_URL"] = "https://example.supabase.co"
    at.secrets["SUPABASE_KEY"] = "sb_publishable_test"
    at.run()
    assert not at.exception
    assert at.title[0].value.startswith("🔐")


def login_page_with_auth(monkeypatch, sign_up=None, sign_in=None):
    import supabase

    auth = types.SimpleNamespace(sign_up=sign_up, sign_in_with_password=sign_in)
    monkeypatch.setattr(supabase, "create_client",
                        lambda *a, **k: types.SimpleNamespace(auth=auth, table=lambda n: FakeQuery(n, False)))
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["SUPABASE_URL"] = "https://example.supabase.co"
    at.secrets["SUPABASE_KEY"] = "sb_publishable_test"
    return at.run()


def fill_signup(at):
    at.text_input(key="signup_email").input("new@example.com")
    at.text_input(key="signup_password").input("password1234")
    return click(at, "登録する")


def test_signup_without_email_confirmation_logs_in(monkeypatch):
    at = login_page_with_auth(monkeypatch, sign_up=lambda creds: types.SimpleNamespace(session=object(), user=USER))
    fill_signup(at)
    assert not at.exception
    assert at.session_state["auth_user"] is USER


def test_signup_with_email_confirmation(monkeypatch):
    at = login_page_with_auth(monkeypatch, sign_up=lambda creds: types.SimpleNamespace(session=None, user=USER))
    fill_signup(at)
    assert any("確認メールを送信しました" in s.value for s in at.success)
    assert at.session_state["auth_user"] is None


def test_signup_email_not_authorized(monkeypatch):
    def refuse(creds):
        raise RuntimeError("Email address not authorized")

    at = login_page_with_auth(monkeypatch, sign_up=refuse)
    fill_signup(at)
    assert any("確認メールを送れなかった" in e.value for e in at.error)


def test_signup_already_registered(monkeypatch):
    def refuse(creds):
        raise RuntimeError("User already registered")

    at = login_page_with_auth(monkeypatch, sign_up=refuse)
    fill_signup(at)
    assert any("登録済みです" in e.value for e in at.error)


def test_login_email_not_confirmed(monkeypatch):
    def refuse(creds):
        raise RuntimeError("Email not confirmed")

    at = login_page_with_auth(monkeypatch, sign_in=refuse)
    at.text_input(key="login_email").input("new@example.com")
    at.text_input(key="login_password").input("password1234")
    click(at, "ログイン")
    assert any("確認が済んでいません" in e.value for e in at.error)


@pytest.mark.parametrize("page", ["title", "disclaimer", "view_mode", "industry_select", "help"])
def test_simple_pages_render(make_app, page):
    assert not make_app(page).exception


def test_db_failure_falls_back_to_sample(make_app):
    at = make_app("company_data", db_fail=True, selected_industry="1.電機・電子機器")
    assert not at.exception
    assert any("サンプル（架空）" in w.value for w in at.warning)


def test_chart_hides_metrics_without_data(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    options = next(s for s in at.selectbox if s.label == "表示する指標").options
    assert "平均年収（万）" in options and "営業利益率（％）" in options
    assert "海外売上比率（％）" not in options and "来期成長率予想（％）" not in options
    assert any("グラフの選択肢から外しています" in c.value for c in at.caption)


def test_chart_keeps_all_metrics_for_sample_data(make_app):
    at = make_app("company_data", db_fail=True, selected_industry="1.電機・電子機器")
    options = next(s for s in at.selectbox if s.label == "表示する指標").options
    assert "海外売上比率（％）" in options  # サンプルは全指標がそろっている


def test_edinet_search_and_median(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert not at.exception
    # 手入力社(5000万)は中央値に入らない／兼業の会社(600万)は入る／中央値なので外れ値に引っ張られない
    assert any("平均年収 750.0万円" in c.value for c in at.caption)
    at.text_input(key="company_search_input").input("トヨタ").run()
    click(at, "検索")
    assert at.selectbox(key="candidate_select").options == [
        "トヨタ自動車株式会社［7203］（EDINET）", "トヨタ紡織株式会社［3116］（EDINET）"]
    click(at, "この企業を業界と比較する")
    result = at.session_state["comparison_result"]
    assert result["平均年収（万）"]["judgement"].startswith("業界中央値より高い")
    assert result["売上高成長率（％）"]["judgement"].startswith("業界中央値並み")
    assert result["平均年齢（歳）"]["score"] is None  # 創業年が不明ならスコア対象外
    assert at.session_state["selected_edinet_code"] == "E00001"


def test_result_page_ai_disabled_with_placeholder_key(make_app):
    at = make_app("result", secrets={"ANTHROPIC_API_KEY": "sk-ant-..."}, selected_industry="9.輸送用機器",
                  selected_company="トヨタ自動車株式会社", selected_edinet_code="E00001")
    assert not at.exception
    assert any("AI要約は、管理者が" in c.value for c in at.caption)
    assert not any("要約する" in b.label for b in at.button)


def test_result_page_ai_summary(make_app, monkeypatch):
    import ai_summary

    calls = []
    monkeypatch.setattr(ai_summary, "summarize", lambda p, prompt, key, model: calls.append(p) or f"{p}の要約")
    at = make_app("result", secrets={"OPENAI_API_KEY": "real-looking-key", "OPENAI_MODEL": "gpt-x"},
                  selected_industry="9.輸送用機器", selected_company="トヨタ自動車株式会社",
                  selected_edinet_code="E00001")
    button = next(b for b in at.button if "要約する" in b.label)
    button.click().run()
    assert not at.exception
    assert calls == ["openai"] and at.session_state["ai_calls"] == 1
    assert any("openaiの要約" in m.value for m in at.markdown)


def test_secondary_industry_is_labeled(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    table = at.dataframe[0].value
    reasons = dict(zip(table["企業名"], table["区分"]))
    assert reasons["トヨタ自動車株式会社"] == "主業種"
    assert reasons["東海ガス通信株式会社"] == "兼業（売上の35%）"
    assert "主業種" not in table.columns and "EDINETコード" not in table.columns  # 内部用の列は出さない


def test_baseline_panel_hides_metrics_without_data(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    headline = next(c.value for c in at.caption if c.value.startswith("業界中央値："))
    assert "海外売上比率" not in headline
    lines = [m.value for m in at.markdown]
    assert not any(v.startswith("来期成長率予想：") for v in lines)
    assert any("来期成長率予想" in c.value and "表示していません" in c.value for c in at.caption)


def test_falls_back_when_industries_column_missing(make_app, monkeypatch):
    """DBに industries 列を追加する前でも、従来どおり主業種で表示できる。"""
    def contains(self, *a, **k):
        raise RuntimeError("column companies.industries does not exist")

    monkeypatch.setattr(FakeQuery, "contains", contains, raising=False)
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert not at.exception
    assert any("EDINET（有価証券報告書）の実データ" in i.value for i in at.info)


@pytest.mark.parametrize("query,expected", [
    ("ホンダ", "本田技研工業株式会社"),       # 読み仮名
    ("honda", "本田技研工業株式会社"),        # 英語名
    ("本田技研", "本田技研工業株式会社"),      # 前方一致
    ("7269", "スズキ株式会社"),              # 証券コード
])
def test_search_by_alias(make_app, query, expected):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input(query).run()
    click(at, "検索")
    assert at.selectbox(key="candidate_select").options[0].startswith(expected)


def test_search_finds_company_in_other_industry(make_app):
    """輸送用機器で「NRI」と入力 → IT業界の野村総合研究所に切り替えて比較できる。"""
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input("NRI").run()
    click(at, "検索")
    assert any("別の業界のデータにありました" in i.value for i in at.info)
    click(at, "「株式会社野村総合研究所」を 2.IT・ソフト・SI で比較する")
    assert not at.exception
    assert at.session_state["selected_industry"] == "2.IT・ソフト・SI"
    assert at.selectbox(key="candidate_select").options[0].startswith("株式会社野村総合研究所")


def test_unknown_company_goes_to_manual_input(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input("存在しない架空商事").run()
    click(at, "検索")
    assert any("該当企業が見つかりません" in w.value for w in at.warning)


def test_sidebar_guide_on_every_page(make_app):
    at = make_app("title")
    assert any(s.value == "📖 読み方ミニガイド" for s in at.sidebar.subheader)
    at.sidebar.selectbox(key="sidebar_guide_item").set_value("平均年収").run()
    assert any("【従業員】欄" in i.value for i in at.sidebar.info)


def test_help_page_has_metric_guide(make_app):
    at = make_app("help", prev_page="title")
    assert not at.exception
    texts = " ".join(m.value for m in at.markdown)
    assert "平均年齢とセットで見る" in texts       # 指標の見方
    assert "自己資本比率" in texts                 # 点数にしていないが見ておきたいこと


def test_manual_input_has_location_popover(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input("存在しない架空商事").run()
    click(at, "検索")
    texts = " ".join(m.value for m in at.markdown)
    assert "**平均年収** → 【従業員】欄" in texts


def _guide_keys(at):
    return {s.key for s in at.selectbox}


def test_guide_in_sidebar_on_pc(make_app):
    """パソコン：サイドバーにガイド。画面上部のボタンは出さない。"""
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert "sidebar_guide_item" in _guide_keys(at)
    assert "popover_guide_item" not in _guide_keys(at)


def test_guide_as_button_on_mobile(make_app, monkeypatch):
    """スマホ：サイドバーは使わず、画面上部のボタン（小窓）からガイドを開く。"""
    import shikiho_guide
    monkeypatch.setattr(shikiho_guide, "is_mobile_user_agent", lambda ua: True)
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert not at.exception
    assert "popover_guide_item" in _guide_keys(at)
    assert "sidebar_guide_item" not in _guide_keys(at)
    assert not at.sidebar.subheader


def _vega_specs(at):
    import json

    found = []

    def walk(node):
        children = getattr(node, "children", None)
        for ch in (children.values() if isinstance(children, dict) else children or []):
            proto = getattr(ch, "proto", None)
            if proto is not None and hasattr(proto, "spec") and getattr(ch, "type", "") == "vega_lite_chart":
                found.append(json.loads(proto.spec))
            walk(ch)

    walk(at._tree)
    return found


def test_chart_is_vertical_on_pc(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    bars = _vega_specs(at)[0]["layer"][0]["encoding"]
    assert bars["x"]["field"] == "表示名" and bars["y"]["type"] == "quantitative"
    assert "トヨタ自動車" in bars["x"]["sort"]          # 「株式会社」を省いた短い社名


def test_chart_is_horizontal_on_mobile(make_app, monkeypatch):
    import shikiho_guide
    monkeypatch.setattr(shikiho_guide, "is_mobile_user_agent", lambda ua: True)
    at = make_app("company_data", selected_industry="9.輸送用機器")
    spec = _vega_specs(at)[0]
    bars = spec["layer"][0]["encoding"]
    assert bars["y"]["field"] == "表示名" and bars["x"]["type"] == "quantitative"
    assert spec["height"] >= 240  # 社数に応じて縦に伸びる


@pytest.mark.parametrize("column", ["企業名", "平均年収（万）", "決算期"])
def test_clicking_any_cell_selects_company(make_app, column):
    """企業データ一覧の行のどのセルをクリックしても → 検索欄に入り、比較され、グラフで赤くなる。"""
    at = make_app("company_data", selected_industry="9.輸送用機器",
                  company_table={"selection": {"rows": [], "columns": [], "cells": [(1, column)]}})
    assert not at.exception
    assert at.session_state["company_search_input"] == "本田技研工業株式会社"
    assert at.session_state["selected_company"] == "本田技研工業株式会社"
    assert at.session_state["comparison_result"]
    bars = _vega_specs(at)[0]["layer"][0]
    assert "本田技研工業" in bars["encoding"]["x"]["sort"]


def _html_bodies(at):
    bodies = []

    def walk(node):
        children = getattr(node, "children", None)
        for ch in (children.values() if isinstance(children, dict) else children or []):
            proto = getattr(ch, "proto", None)
            if getattr(ch, "type", "") == "html" and proto is not None:
                bodies.append(proto.body)
            walk(ch)

    walk(at._tree)
    return bodies


def test_click_highlights_row_and_scrolls_to_search(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器",
                  company_table={"selection": {"rows": [], "columns": [], "cells": [(1, "企業名")]}})
    assert not at.exception
    html = "\n".join(_html_bodies(at))
    assert 'id="company-search-anchor"' in html
    assert 'shikihoScrollToElement("company-search-anchor")' in html   # ゆっくりスクロールする
    # 選んだ行は表全体で色付けされる（表の値は数値の表示を整えたもの）
    assert at.dataframe[0].value["企業名"].tolist()[1] == "本田技研工業株式会社"


def test_no_scroll_without_click(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert not any('shikihoScrollToElement("company-search-anchor")' in h for h in _html_bodies(at))


def test_back_to_top_button_on_every_page(make_app):
    for page in ("title", "company_data", "help"):
        at = make_app(page, selected_industry="9.輸送用機器", prev_page="title")
        assert any("shikiho-to-top" in h for h in _html_bodies(at)), page


def test_chart_has_hover_and_click(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    spec = _vega_specs(at)[0]
    base, top = spec["layer"][0], spec["layer"][1]
    # 同じ棒を2枚重ね、上の棒（補色）をカーソルが載ったときだけ見せる。カーソルとクリックは上の棒で受け取る
    params = {p["name"]: p.get("views", []) for p in spec.get("params", [])}
    assert top["name"] in params["hover"] and top["name"] in params["pick"]
    assert top["encoding"]["color"]["field"] == "補色"
    assert top["encoding"]["opacity"]["condition"]["value"] == 1 and top["encoding"]["opacity"]["value"] == 0
    assert top["mark"]["cursor"] == "pointer"
    assert base["encoding"]["color"]["scale"]["domain"] == ["選択中の企業", "その他"] or         base["encoding"]["color"]["scale"]["domain"] == ["その他"]


def test_smooth_scroll_helpers_installed(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    html = " ".join(_html_bodies(at))
    assert "shikihoSmoothScrollTo" in html and "requestAnimationFrame" in html
    assert "prefers-reduced-motion" in html


RESULT_STATE = dict(selected_industry="9.輸送用機器", selected_company="トヨタ自動車株式会社",
                    selected_edinet_code="E00001")


def test_normal_user_saves_result(make_app):
    at = make_app("result", **RESULT_STATE)
    click(at, "終了する（保存してリセット）")
    assert not at.exception
    assert [t for t, _ in INSERTS] == ["results"]


def test_viewer_does_not_save_result(make_app):
    """閲覧専用アカウント：結果を保存しない（ボタン名も変わり、案内が出る）"""
    at = make_app("result", user=VIEWER, **RESULT_STATE)
    assert any("閲覧専用アカウント" in i.value for i in at.info)
    assert not any(b.label == "終了する（保存してリセット）" for b in at.button)
    click(at, "終了する（リセット）")
    assert not at.exception
    assert INSERTS == []
    assert at.session_state["page"] == "title"


def test_viewer_notice_on_title(make_app):
    at = make_app("title", user=VIEWER)
    assert any("閲覧専用アカウント" in i.value for i in at.info)
    assert not any("管理者ページ" in b.label for b in at.button)


def _table_heights(make_app, monkeypatch):
    """企業データ一覧（key=company_table）を描いたときの height 引数を記録する"""
    import streamlit as st

    heights, original = [], st.dataframe

    def spy(*args, **kwargs):
        if kwargs.get("key") == "company_table":
            heights.append(kwargs.get("height"))
        return original(*args, **kwargs)

    monkeypatch.setattr(st, "dataframe", spy)
    make_app("company_data", selected_industry="9.輸送用機器")
    return heights


def test_company_table_is_shorter_on_mobile(make_app, monkeypatch):
    import shikiho_guide
    assert _table_heights(make_app, monkeypatch) == ["auto"]
    monkeypatch.setattr(shikiho_guide, "is_mobile_user_agent", lambda ua: True)
    assert _table_heights(make_app, monkeypatch)[-1] == 213


def test_disclaimer_goes_to_view_mode(make_app):
    at = make_app("disclaimer")
    click(at, "理解した")
    assert at.session_state["page"] == "view_mode"


def test_menu_company_goes_to_industry_select(make_app):
    at = make_app("view_mode")
    at.button(key="menu_company").click().run()
    assert at.session_state["page"] == "industry_select"


def test_menu_quiz_goes_to_quiz(make_app):
    at = make_app("view_mode")
    at.button(key="menu_quiz").click().run()
    assert not at.exception
    assert at.session_state["page"] == "quiz"


def test_industry_select_all_companies(make_app):
    at = make_app("industry_select")
    at.selectbox[0].set_value("🌐 全企業（業界を問わずまとめて見る）").run()
    click(at, "次へ")
    assert not at.exception
    assert at.session_state["page"] == "company_data"
    assert at.session_state["selected_industry"] == "全業界"
    assert any("【全業界】" in t.value for t in at.title)
    table = at.dataframe[0].value
    # 業界を問わず全社（EDINET 7社＋手入力1社）が1回ずつ並び、区分には各社の業界が出る
    assert len(table) == 8 and table["企業名"].is_unique
    assert "2.IT・ソフト・SI" in set(table["区分"])
    assert any(c.value.startswith("全業界の中央値：") for c in at.caption)


def test_all_industries_search_and_compare(make_app):
    at = make_app("company_data", selected_industry="全業界")
    at.text_input(key="company_search_input").input("NRI").run()
    click(at, "検索")
    click(at, "この企業を業界と比較する")
    assert not at.exception
    assert at.session_state["selected_company"] == "株式会社野村総合研究所"


def test_all_industries_falls_back_to_all_samples(make_app):
    import streamlit as st
    st.cache_data.clear()  # ほかのテストで読み込んだ「全業界」のデータが残らないように
    at = make_app("company_data", db_fail=True, selected_industry="全業界")
    assert not at.exception
    assert len(at.dataframe[0].value) == 80  # 16業界×5社のサンプル


# ---------------------------------------------------------------------------
# 企業データクイズ
# ---------------------------------------------------------------------------
def _answer_current(at, correct=True):
    """今の問題に答える（correct=False なら、わざとまちがえる）。"""
    import quiz_bank
    qid = at.session_state["quiz_set"][at.session_state["quiz_pos"]]
    q = quiz_bank.BY_ID[qid]
    nonce = at.session_state["quiz_nonce"]
    if q["type"] == "calc":
        key = f"quiz_calc_{nonce}_{qid}"
        at.number_input(key=key).set_value(q["answer"] if correct else q["answer"] + 5).run()
        return qid, at.button(key=f"{key}_go").click().run()
    if q["type"] == "ox":
        index = 0 if q["answer"] == correct else 1
    else:
        index = q["answer"] if correct else (q["answer"] + 1) % len(q["options"])
    return qid, at.button(key=f"quiz_opt_{nonce}_{qid}_{index}").click().run()


def test_quiz_answer_is_saved(make_app):
    at = make_app("quiz")
    at.button(key="quiz_start_A").click().run()
    assert len(at.session_state["quiz_set"]) == 5
    qid, at = _answer_current(at)
    assert not at.exception
    assert INSERTS == [("quiz_answers", {"question_id": qid, "correct": True})]
    assert any(b.label == "次へ →" for b in at.button)
    assert any("正解！" in s.value for s in at.success)


def test_quiz_viewer_is_not_saved(make_app):
    at = make_app("quiz", user=VIEWER)
    assert any("閲覧専用アカウント" in i.value for i in at.info)
    at.button(key="quiz_start_D").click().run()
    _, at = _answer_current(at, correct=False)
    assert INSERTS == []
    assert len(at.session_state["quiz_history"]) == 1  # 画面を開いている間は残る


def test_quiz_history_kept_when_switching_type(make_app):
    at = make_app("quiz")
    at.button(key="quiz_start_A").click().run()
    _, at = _answer_current(at)
    click(at, "やめる（ここまでの記録は残ります）")
    at.button(key="quiz_start_G").click().run()
    _, at = _answer_current(at)
    assert len(at.session_state["quiz_history"]) == 2


def test_quiz_loads_history_and_retries_wrong(make_app):
    QUIZ_ROWS_DATA = [{"question_id": "A01", "correct": True, "answered_at": "2026-11-01T00:00:00+00:00"},
                      {"question_id": "D03", "correct": False, "answered_at": "2026-11-02T00:00:00+00:00"}]

    def make():
        QUIZ_ROWS.extend(QUIZ_ROWS_DATA)

    at = make_app("title")  # make_app が記録を空にするので、そのあとで入れる
    make()
    at.session_state["page"] = "quiz"
    at.run()
    assert not at.exception
    assert [m.value for m in at.metric][:3] == ["2 / 62", "1", "1"]
    click(at, "📕 前回まちがえた問題に再挑戦（1問）")
    assert at.session_state["quiz_set"] == ["D03"]


def test_quiz_calc_and_result(make_app):
    at = make_app("quiz")
    at.button(key="quiz_start_F").click().run()
    for _ in range(5):
        _, at = _answer_current(at)
        next(b for b in at.button if b.label in ("次へ →", "結果を見る")).click().run()
    assert not at.exception
    assert any("結果：5 / 5 問正解" in h.value for h in at.subheader)


def test_quiz_button_on_result_page(make_app):
    at = make_app("result", **RESULT_STATE)
    at.button(key="quiz_from_result").click().run()
    assert not at.exception
    assert at.session_state["page"] == "quiz"
    click(at, "← 戻る")
    assert at.session_state["page"] == "result"


def test_quiz_button_after_comparison(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input("7203").run()
    click(at, "検索")
    click(at, "この企業を業界と比較する")
    at.button(key="quiz_from_company_data").click().run()
    assert at.session_state["page"] == "quiz"


def test_complementary_color():
    import ast
    import colorsys
    # analysis02 は読み込むとアプリが動くので、関数だけを取り出して確かめる
    tree = ast.parse(Path(APP).read_text(encoding="utf-8"))
    func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "complementary_color")
    ns = {"colorsys": colorsys}
    exec(compile(ast.Module(body=[func], type_ignores=[]), APP, "exec"), ns)
    comp = ns["complementary_color"]
    assert comp("#ff0000") == "#00ffff"
    assert comp("#4C72B0") != "#4C72B0"
    assert comp("#9e9e9e") in ("#111111", "#eeeeee")  # 灰色は白か黒


def test_all_industries_chart_colored_by_industry(make_app):
    import streamlit as st
    st.cache_data.clear()  # ほかのテストで読み込んだ「全業界」のデータが残らないように
    at = make_app("company_data", selected_industry="全業界")
    spec = _vega_specs(at)[0]
    base = spec["layer"][0]
    color = base["encoding"]["color"]
    assert color["field"] == "凡例" and color["legend"]["title"] == "業界"
    assert "2.IT・ソフト・SI" in color["scale"]["domain"]
    assert spec["layer"][1]["encoding"]["color"]["field"] == "補色"
    assert "stroke" in base["encoding"]  # 選択中の企業は黒い枠


def test_switch_industry_on_company_page(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.selectbox(key="industry_switch").set_value("🌐 全企業（業界を問わずまとめて見る）").run()
    assert not at.exception
    assert at.session_state["selected_industry"] == "全業界"
    assert any("【全業界】" in t.value for t in at.title)
    at.selectbox(key="industry_switch").set_value("2.IT・ソフト・SI").run()
    assert at.session_state["selected_industry"] == "2.IT・ソフト・SI"
    assert at.selectbox(key="industry_switch").value == "2.IT・ソフト・SI"


def test_selected_company_label_is_red(make_app):
    """バーの色が業界を表す全企業のグラフでも、選んだ企業が分かるように、軸の社名を赤い太字にする。"""
    at = make_app("company_data", selected_industry="9.輸送用機器")
    at.text_input(key="company_search_input").input("7203").run()
    click(at, "検索")
    click(at, "この企業を業界と比較する")
    axis = _vega_specs(at)[0]["layer"][0]["encoding"]["x"]["axis"]
    assert axis["labelColor"]["condition"]["test"] == 'datum.value === "トヨタ自動車"'
    assert axis["labelColor"]["condition"]["value"] == "#d62728"
    assert axis["labelFontWeight"]["condition"]["value"] == "bold"


def test_no_label_style_without_selection(make_app):
    at = make_app("company_data", selected_industry="9.輸送用機器")
    axis = _vega_specs(at)[0]["layer"][0]["encoding"]["x"]["axis"]
    assert "labelColor" not in axis


def _mobile(monkeypatch):
    import shikiho_guide
    monkeypatch.setattr(shikiho_guide, "is_mobile_user_agent", lambda ua: True)


def test_mobile_industry_select_is_one_tap(make_app, monkeypatch):
    """スマホ：業界はボタンで並び、1回タップするだけで企業データの画面に進む（選択欄・次へボタンは出さない）。"""
    _mobile(monkeypatch)
    at = make_app("industry_select")
    assert not at.exception
    assert not [sb for sb in at.selectbox if sb.label == "業界"]
    pills = at.pills(key="industry_pills")
    assert pills.options[0].endswith("全企業") and "通信" in pills.options  # 番号を省いた短い名前
    pills.set_value("3.通信").run()
    assert at.session_state["page"] == "company_data"
    assert at.session_state["selected_industry"] == "3.通信"
    assert any("【3.通信業界】" in t.value for t in at.title)


def test_mobile_switch_industry_on_company_page(make_app, monkeypatch):
    _mobile(monkeypatch)
    at = make_app("company_data", selected_industry="9.輸送用機器")
    assert any("業界を切り替える（今：9.輸送用機器業界）" in e.label for e in at.expander)
    at.pills(key="industry_switch_pills").set_value("🌐 全企業（業界を問わずまとめて見る）").run()
    assert not at.exception
    assert at.session_state["selected_industry"] == "全業界"
    assert at.session_state["page"] == "company_data"
