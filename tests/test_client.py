import base64, json
from eth_account import Account
from eth_account.messages import encode_defunct
from unittest.mock import patch
from nat_telegraph.client import TelegraphClient, escrow_header, evidence_problem

KEY = "0x" + "11" * 32

def test_escrow_header_signs_the_template():
    req = {"scheme": "escrow", "network": "eip155:11155111", "payTo": "0xabc", "amount": "10000",
           "extra": {"message": "pay {from} {nonce} {validAfter} {validBefore}"}}
    env = json.loads(base64.b64decode(escrow_header(KEY, req, now=1000)))
    a = env["payload"]["authorization"]
    assert (a["value"], a["validAfter"], a["validBefore"]) == ("10000", "990", "1060")
    msg = f"pay {a['from'].lower()} {a['nonce']} 990 1060"
    assert Account.recover_message(encode_defunct(text=msg), signature=env["payload"]["signature"]) == a["from"]

def test_evidence_gate():
    ok = {"ok": True, "result": {"price_usd": 1.0}}
    assert evidence_problem(ok) is None
    assert evidence_problem({"ok": True, "result": "I cannot provide real-time rates"})
    assert evidence_problem({"ok": True, "result": {"found": False}})
    assert evidence_problem({"ok": True, "result": {"a": None, "b": None, "c": 1}})
    assert evidence_problem({"ok": False, "error": "HTTP 502"}) == "HTTP 502"


def test_ask_reliable_rebuys_and_remembers_bad_miners():
    client = TelegraphClient(private_key=KEY)
    calls = []

    def fake_ask(intent, query=None, params=None, miner_id=None):
        calls.append((intent, miner_id))
        if miner_id is None:
            return {"usable": False, "miner_id": "6274", "problem": "the answer carried no fields", "receipt": {"receipt_hash": "0xbad"}}
        if miner_id == "9999":
            return {"usable": False, "miner_id": "9999", "problem": "no_compatible_miner", "receipt": None}
        return {"usable": True, "miner_id": miner_id, "problem": None, "result": {"certificate_valid": True}, "receipt": {"receipt_hash": "0xgood"}}

    with patch.object(client, "ask", side_effect=fake_ask):
        res1 = client.ask_reliable("SSL_VERIFICATION_CERT", fallback_miners=["9999", "6255"])
        assert res1["usable"] is True
        assert res1["miner_id"] == "6255"
        assert res1["rebought_from"]["miner_id"] == "6274"
        assert ("SSL_VERIFICATION_CERT", "9999") in client.unusable_miners

        calls.clear()
        res2 = client.ask_reliable("SSL_VERIFICATION_CERT", fallback_miners=["9999", "6255"])
        assert res2["miner_id"] == "6255"
        # 9999 was remembered as unusable for SSL_VERIFICATION_CERT and skipped on the second call
        assert calls == [("SSL_VERIFICATION_CERT", None), ("SSL_VERIFICATION_CERT", "6255")]
