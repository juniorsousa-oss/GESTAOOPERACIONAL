"""Contract tests for the native login, without contacting Supabase."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import controle_acesso as login


class Stop(Exception):
    pass


class Rerun(Exception):
    pass


def exercise(submission, *, accepted=False, retry=0):
    client = object()
    fake_st = Mock(session_state={"_gestao_login_retry": retry})
    fake_st.rerun.side_effect = Rerun
    fake_st.stop.side_effect = Stop
    mount = Mock(return_value=SimpleNamespace(submit=submission))
    result = (client, None) if accepted else (None, "rejeitado")
    with (
        patch.object(login, "st", fake_st),
        patch.object(login, "cliente_autenticado", return_value=None),
        patch.object(login, "_login_form_component", return_value=mount),
        patch.object(login, "autenticar", return_value=result) as authenticate,
        patch.object(login, "obter_ou_criar_perfil") as profile,
    ):
        try:
            login.render_login()
        except (Stop, Rerun) as exc:
            status = type(exc)
        else:
            raise AssertionError("Login should stop or rerun")
    assert mount.call_args.kwargs["data"] == {"retry": retry}
    return client, fake_st, authenticate, profile, status


_, st, authenticate, profile, status = exercise(None)
assert status is Stop
authenticate.assert_not_called()
profile.assert_not_called()

submitted = {"email": " teste@example.invalid ", "password": " mock pass "}
_, st, authenticate, profile, status = exercise(submitted, retry=2)
assert status is Rerun and st.session_state == {"_gestao_login_retry": 3}
authenticate.assert_called_once_with("teste@example.invalid", " mock pass ")
profile.assert_not_called()

client, st, authenticate, profile, status = exercise(submitted, accepted=True, retry=3)
assert status is Rerun and st.session_state == {}
authenticate.assert_called_once_with("teste@example.invalid", " mock pass ")
profile.assert_called_once_with(client)

_, st, authenticate, profile, status = exercise({"email": "teste@example.invalid", "password": ""})
assert status is Rerun and st.session_state == {"_gestao_login_retry": 1}
authenticate.assert_not_called()
profile.assert_not_called()

# Check that the framework installed for this app can register the component.
assert callable(login._login_form_component())
print("GESTAO_LOGIN_NATIVO_OK")

# Push the actual protocol event used by Streamlit 1.54.0. This covers widget
# registration, dispatcher/serde behavior and removal of transient values.
import json
from streamlit.components.v2.bidi_component.main import _make_trigger_id
from streamlit.proto.WidgetStates_pb2 import WidgetStates
from streamlit.testing.v1 import AppTest

app = AppTest.from_string("""
from unittest.mock import patch
from streamlit.runtime import Runtime
from streamlit.components.v2.component_manager import BidiComponentManager
import streamlit as st
import controle_acesso as login

# AppTest mocks Runtime; mount the same component manager used by the server.
Runtime.instance().bidi_component_registry = BidiComponentManager()
login._login_form_component.cache_clear()

def fake_authenticate(email, password):
    assert email == "fixture@example.invalid"
    st.session_state.calls = st.session_state.get("calls", 0) + 1
    if password != "correct fixture":
        return None, "invalid"
    st.session_state.authenticated = True
    return object(), None

client = object() if st.session_state.get("authenticated") else None
with (
    patch.object(login, "cliente_autenticado", return_value=client),
    patch.object(login, "autenticar", side_effect=fake_authenticate),
    patch.object(login, "obter_ou_criar_perfil", return_value={"ativo": True}),
):
    login.render_login()
    st.write("Área autenticada")
""").run()
assert not app.exception and len(app.get("bidi_component")) == 1


def submit_to_streamlit(password):
    proto = app.get("bidi_component")[0].proto
    assert "name=\"username\"" in proto.html_content and not proto.isolate_styles
    states = WidgetStates()
    event = states.widgets.add()
    event.id = _make_trigger_id(proto.id, "events")
    event.json_trigger_value = json.dumps(
        [{"event": "submit", "value": {"email": "fixture@example.invalid", "password": password}}]
    )
    app._run(states)
    assert not app.exception
    assert password not in repr(app.session_state)


submit_to_streamlit("wrong fixture")
assert app.session_state["calls"] == 1 and app.session_state["_gestao_login_retry"] == 1
assert len(app.get("bidi_component")) == 1
assert json.loads(app.get("bidi_component")[0].proto.json) == {"retry": 1}
app.run()
assert app.session_state["calls"] == 1

submit_to_streamlit("correct fixture")
assert app.session_state["calls"] == 2 and app.session_state["authenticated"]
assert app.markdown[0].value == "Área autenticada"
app.run()
assert not app.get("bidi_component")
print("GESTAO_LOGIN_STREAMLIT_TRIGGER_OK")
