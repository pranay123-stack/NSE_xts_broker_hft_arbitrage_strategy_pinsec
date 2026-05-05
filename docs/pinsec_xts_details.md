=======================================================================================================

1. download xts github
2. modify config.ini seperately for market data and interactive data for root or anything
else while running ,so before connecting to market socket or interactive socket pass root webapi to override config.ini , so no need for two config.ini files

example
root = root=https://imt.irage.in -market data
root=  http://103.174.107.143:3000/interactive -interactive data


3. in requirements.txt , remove python-engineio and  python-socketio from requirements.txt then do
pip install python-engineio==3.14.2 python-socketio==4.6.0


4. then test marketdatasocketexample file  ,but give api key secret key and client id properly



also follow docs + example.py for rest api of market data api or interactive data api


#--------------docs----------------------------
https://symphonyfintech.com/xtsapi/
https://github.com/symphonyfintech/xts-pythonclient-api-sdk



#-----------stackoverflow-----------------------------
https://stackoverflow.com/questions/66809068/python-socketio-open-packet-not-returned-by-the-server

