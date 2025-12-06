# app/services/blockchain_service.py
from web3 import Web3
import json, os
from dotenv import load_dotenv

load_dotenv()

def get_web3():
    rpc_url = os.getenv("RPC_URL")
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    if not w3.is_connected():
        raise Exception("Web3 connection failed")
    return w3

def get_factory_contract():
    w3 = get_web3()
    factory_address = Web3.to_checksum_address(os.getenv("FACTORY_CONTRACT"))
    with open("app/contracts/factory_abi.json") as f:
        abi = json.load(f)
    return w3.eth.contract(address=factory_address, abi=abi)