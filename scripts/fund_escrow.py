"""Mint Sepolia test USDC and deposit it into the Telegraph Diamond escrow contract.

Uses:
  - Test USDC: 0xcc194e1a843B658526D0D5C431f670028582Ae17 (public mint(address,uint256))
  - Diamond:   0x72a70e949362670Bf8bceAd24eFC5b8f950aa08b (depositUSDC(uint256))
"""
from __future__ import annotations

import argparse
import os

from eth_account import Account
from web3 import Web3

USDC_ADDR = Web3.to_checksum_address("0xcc194e1a843B658526D0D5C431f670028582Ae17")
DIAMOND_ADDR = Web3.to_checksum_address("0x72a70e949362670Bf8bceAd24eFC5b8f950aa08b")
DEFAULT_RPC = "https://ethereum-sepolia-rpc.publicnode.com"

USDC_ABI = [
    {"name": "mint", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "to", "type": "address"}, {"name": "amount", "type": "uint256"}], "outputs": []},
    {"name": "approve", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "spender", "type": "address"}, {"name": "amount", "type": "uint256"}],
     "outputs": [{"name": "", "type": "bool"}]},
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "account", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
]
DIAMOND_ABI = [
    {"name": "depositUSDC", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "amount", "type": "uint256"}], "outputs": []},
]


def _send(w3: Web3, acct: Account, fn, nonce: int) -> str:
    priority = w3.to_wei(1, "gwei")
    max_fee = max(w3.eth.gas_price * 2, priority * 2)
    est_gas = fn.estimate_gas({"from": acct.address})
    tx = fn.build_transaction({
        "from": acct.address,
        "nonce": nonce,
        "chainId": 11155111,
        "gas": int(est_gas * 1.3),
        "maxFeePerGas": max_fee,
        "maxPriorityFeePerGas": priority,
    })
    signed = acct.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    if receipt["status"] != 1:
        raise RuntimeError(f"Transaction failed: {tx_hash.hex()}")
    return tx_hash.hex()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--usdc", type=float, default=5.0, help="Test USDC to mint & deposit")
    ap.add_argument("--rpc", default=os.environ.get("SEPOLIA_RPC", DEFAULT_RPC))
    args = ap.parse_args()

    key = os.environ.get("TELEGRAPH_AGENT_KEY")
    if not key:
        key_file = os.path.expanduser("~/.telegraph-agent-key")
        if os.path.exists(key_file):
            key = open(key_file, encoding="utf-8").read().strip()
    if not key:
        raise RuntimeError("Set TELEGRAPH_AGENT_KEY or save key in ~/.telegraph-agent-key")

    w3 = Web3(Web3.HTTPProvider(args.rpc))
    acct = Account.from_key(key)
    eth_bal = w3.from_wei(w3.eth.get_balance(acct.address), "ether")
    print(f"Wallet: {acct.address} (Sepolia ETH: {eth_bal})")
    if eth_bal == 0:
        raise SystemExit("Wallet has 0 Sepolia ETH — send ~0.005 Sepolia ETH for gas first.")

    amount = int(round(args.usdc * 1_000_000))
    usdc = w3.eth.contract(address=USDC_ADDR, abi=USDC_ABI)
    diamond = w3.eth.contract(address=DIAMOND_ADDR, abi=DIAMOND_ABI)

    nonce = w3.eth.get_transaction_count(acct.address)
    print("1/3 Minting test USDC...")
    print("   tx:", _send(w3, acct, usdc.functions.mint(acct.address, amount), nonce))
    print("2/3 Approving Diamond...")
    print("   tx:", _send(w3, acct, usdc.functions.approve(DIAMOND_ADDR, amount), nonce + 1))
    print("3/3 Depositing into Diamond escrow...")
    print("   tx:", _send(w3, acct, diamond.functions.depositUSDC(amount), nonce + 2))
    print("Done! Escrow funded.")


if __name__ == "__main__":
    main()
