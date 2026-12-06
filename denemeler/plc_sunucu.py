"""Basit Modbus TCP sunucusu (pymodbus 3.16). Sadece bu bilgisayardan erisilir.
Calistirma: python denemeler/plc_sunucu.py [port]   (varsayilan port 5021)"""
import sys

from pymodbus.datastore import (
    ModbusDeviceContext,
    ModbusSequentialDataBlock,
    ModbusServerContext,
)
from pymodbus.server import StartTcpServer

port = int(sys.argv[1]) if len(sys.argv) > 1 else 5021
kayitlar = ModbusDeviceContext(hr=ModbusSequentialDataBlock(1, [0] * 100))
baglam = ModbusServerContext(kayitlar, single=True)

print(f"PLC sunucusu calisiyor: 127.0.0.1:{port} (durdurmak icin Ctrl+C)")
StartTcpServer(context=baglam, address=("127.0.0.1", port))