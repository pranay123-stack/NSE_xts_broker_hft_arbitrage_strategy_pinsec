from datetime import datetime
from Connect import XTSConnect
from Connect import XTSCommon
import configparser
import os
from datetime import datetime
import socketio
from TouchlineEvent import Touchline
from MarketDepthEvent import MarketDepthEvent
from OpenInterestEvent import OpenInterest
from binary_reader import BinaryReader
import zlib
import logging
from logging.handlers import RotatingFileHandler

API_KEY = "b3ddf1c528f8ad3a2b9544"
API_SECRET = "Ulfx670@YN"
source = "WEBAPI"
broadcastmode = "Full"  #Full, Partial, Binary
url = "https://imt.irage.in"
log_file = "market_data.log"
max_size = 20 * 1024 * 1024
backup_count = 10000

#  Create a logger
logger = logging.getLogger("RotationalLogger")
logger.setLevel(logging.DEBUG)

b = bytearray()
xt = XTSConnect(API_KEY, API_SECRET, source,"","")


response = xt.marketdata_login()
print("Login Response -->", response)

set_marketDataToken = response['result']['token']
set_muserID = response['result']['userID'] 

Instruments = [ {'exchangeSegment':2, 'exchangeInstrumentID':58927}]
subresponse = xt.send_subscription(Instruments, 1501)
print("Subscribe Response -->", subresponse)





class MDSocket_io(socketio.Client):
    def __init__(self, url, token, userID):
        self.sid = socketio.Client(logger=False, engineio_logger=False, ssl_verify=False)
        self.eventlistener = self.sid
        self.sid.on('connect', self.on_connect)
        self.sid.on('message', self.on_message)
        self.sid.on('1505-json-full', self.on_candledata)
        self.sid.on('xts-binary-packet', self.on_xts_binary_packet)
        self.sid.on('disconnect', self.on_disconnect)
        self.userID = userID
        publishFormat = 'JSON'
        self.token = token
        self.url = url
        print("token-->",self.token)
        port = f'{self.url}/?token='

        self.connection_url = port + token + '&userID=' + self.userID + '&publishFormat=' + publishFormat + '&broadcastMode=Full'

    def connect(self, headers={}, transports='websocket', namespaces=None, socketio_path='apibinarymarketdata/socket.io',
                verify=False):
        url = self.connection_url
        self.sid.connect(url, headers, transports, namespaces, socketio_path)
        self.sid.wait()
        self.sid.disconnect()

    def on_connect(self):
        print('Market Data Socket connected successfully!')

    def on_message(self, data):
        print('I received a message!' + data)
    
    def on_candledata(self, data):
        # print('Candle Data received:', data)
        logger.info("Candle Data: %s", data)
    
    def pako_inflate_raw(self, data):
        decompress = zlib.decompressobj(-15)
        decompressed_data = decompress.decompress(data)
        decompressed_data += decompress.flush()
        return decompressed_data

    def on_xts_binary_packet(self, data):
        try:
            logger.info("Received XTS Binary Packet: %s", data)
            a = bytearray(data)   
            offset = 0
            count = 0
            currentsize = 0
            isnextpacket = True
            datalen=len(a)
            packetcount = 0
            br = BinaryReader(data)
            packetSize = 0
            uncompressedPacketSize = 0
            nextdata = a
            while (isnextpacket): 
                nextdata = a[offset:datalen]
                br = BinaryReader(nextdata)
                isGzipCompressed = br.read_int8()
                offset=offset+1
                if (isGzipCompressed == 1): 
                    nextdata = a[offset:datalen]
                    br = BinaryReader(nextdata)
                    messageCode = br.read_uint16()
                    exchangeSegment = br.read_int16()
                    exchangeInstrumentID = br.read_int32()
                    bookType = br.read_int16()
                    marketType = br.read_int16()
                    uncompressedPacketSize = br.read_uint16()
                    compressedPacketSize = br.read_uint16()
                    offset += 16
                    filteredByteArray = a[offset:(offset + compressedPacketSize)]
                    inflate = self.pako_inflate_raw(filteredByteArray)
                    result = bytearray(inflate)
                    r = BinaryReader(result)
                    currentsize = compressedPacketSize  + offset
                    if (currentsize < len(a)): 
                        isnextpacket = True
                        packetcount = 1
                        offset = currentsize
                    else: isnextpacket = False
                    messageCode = str(r.read_uint16())
                    if ("1501" in str(messageCode)) :
                        json_data_1501 = Touchline.deserialize(r,count)
                        print(json_data_1501)
                       
                    elif ("1502" in str(messageCode)):
                        json_data_1502 = MarketDepthEvent.deserialize(r,count)
                        print(json_data_1502)
                     
                    elif ("1510" in str(messageCode)):
                        json_data_1510 = OpenInterest.deserialize(r,count)
                        print(json_data_1510)
                       
                elif (isGzipCompressed == 0): 
                    messageCode = str(br.read_uint16())
                    exchangeSegment = br.read_int16()
                    exchangeInstrumentID = br.read_int32()
                    bookType = br.read_int16()
                    marketType = br.read_int16()
                    uncompressedPacketSize = br.read_uint16()
                    compressedPacketSize = br.read_uint16()
                    offset += 14
                    count = offset                
                    if ("1501" in messageCode) :
                        json_data_1501 = Touchline.deserialize(br,count)
                        print(json_data_1501)
                        
                    elif ("1502" in messageCode):
                        json_data_1502 = MarketDepthEvent.deserialize(br,count)
                        print(json_data_1502)
                         
                    elif ("1510" in messageCode):
                        json_data_1510 = OpenInterest.deserialize(br,count)
                        print(json_data_1510)
                       
                    currentsize = offset+ uncompressedPacketSize  
                    if (currentsize < len(a)): 
                        isnextpacket = True
                        packetcount = 1
                        offset = currentsize 
                    else: isnextpacket = False
        except Exception as e:
            print(e)
    
    def on_disconnect(self):
        print('Market Data Socket disconnected!')

    def on_error(self, data):
        print('Market Data Error', data)
   


soc = MDSocket_io(url, set_marketDataToken, set_muserID)
soc.connect()



