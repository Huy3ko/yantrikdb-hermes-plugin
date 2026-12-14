"""Herkunfts-Erkennung für Runtime-Turns (HeartBeat-Pulse).

Der Text eines HeartBeat-Pulses trägt keinen `[IMPORTANT:`-Marker; die Herkunft
steht an der User-Zeile des Transkripts (platform_message_id = ["plugin", ...],
display_kind = internal_notification).
"""

from __future__ import annotations

import importlib
import json


def _rn(provider_module):
    return importlib.import_module(f"{provider_module.__name__}.runtime_noise")


def _prov(plugin_id: str = "heartbeat2") -> str:
    return json.dumps(
        ["plugin", plugin_id, "agent:main:telegram:dm:694901743", "a" * 32],
        separators=(",", ":"),
    )


class TestParsePluginProvenance:
    def test_plugin_liste_gibt_die_id(self, provider_module):
        assert _rn(provider_module).parse_plugin_provenance(_prov()) == "heartbeat2"

    def test_liste_als_objekt_wird_ebenso_erkannt(self, provider_module):
        assert _rn(provider_module).parse_plugin_provenance(
            ["plugin", "heartbeat2", "agent:main", "x"]) == "heartbeat2"

    def test_numerische_id_ist_keine_herkunft(self, provider_module):
        assert _rn(provider_module).parse_plugin_provenance("130378") is None

    def test_kaputtes_json_ist_keine_herkunft(self, provider_module):
        assert _rn(provider_module).parse_plugin_provenance('["plugin",') is None


class TestClassifyOrigin:
    def test_plugin_stempel_ist_runtime(self, provider_module):
        rn = _rn(provider_module)
        r = rn.classify_origin({"role": "user", "platform_message_id": _prov()})
        assert r["runtime"] is True
        assert r["marker"] == "origin:plugin:heartbeat2"

    def test_display_kind_internal_notification_ist_runtime(self, provider_module):
        rn = _rn(provider_module)
        r = rn.classify_origin({"role": "user", "display_kind": "internal_notification"})
        assert r["runtime"] is True
        assert r["marker"] == "origin:internal_notification"

    def test_display_metadata_plugin_injection_ist_runtime(self, provider_module):
        rn = _rn(provider_module)
        r = rn.classify_origin({
            "role": "user",
            "display_metadata": {"hermes_plugin_injection": True,
                                 "hermes_plugin_id": "heartbeat2"},
        })
        assert r["runtime"] is True
        assert r["marker"] == "origin:plugin:heartbeat2"

    def test_menschliche_nachricht_ist_nicht_runtime(self, provider_module):
        rn = _rn(provider_module)
        r = rn.classify_origin({
            "role": "user",
            "platform_message_id": "130378",
            "display_metadata": {"gateway_input_owner": "x"},
        })
        assert r["runtime"] is False
        assert r["marker"] is None

    def test_kein_dict_ist_nicht_runtime(self, provider_module):
        assert _rn(provider_module).classify_origin(None)["runtime"] is False
