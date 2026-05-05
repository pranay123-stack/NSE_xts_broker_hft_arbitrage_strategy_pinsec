"""
XTS Trading Interactive API V2 - Production Level API Functions
Complete API implementation with detailed documentation and examples

API Documentation: https://symphonyfintech.com/xts-trading-front-end-api-v2/

Function Sequence:
1. USER APIs
   - interactive_login
   - interactive_logout
   - get_profile
   - get_balance

2. ORDER APIs
   - place_order
   - modify_order
   - cancel_order
   - cancelall_order
   - place_bracketorder
   - modify_bracketorder
   - cancel_bracketorder
   - place_cover_order
   - exit_cover_order
   - get_order_book
   - get_order_history
   - get_trade

3. PORTFOLIO APIs
   - get_holding
   - get_position_daywise
   - get_position_netwise
   - convert_position
   - get_dealerposition_daywise
   - get_dealerposition_netwise
   - get_dealer_orderbook
   - get_dealer_tradebook
"""






# from XTConnect import XTSConnect
from Connect import XTSConnect
from typing import Dict, Any, Optional


# ----------------------------------------------------------------------------------------------------------------------
# Interactive
# ----------------------------------------------------------------------------------------------------------------------

# Interactive API Credentials
# API_KEY = "YOUR_API_KEY_HERE"
# API_SECRET = "YOUR_API_SECRET_HERE"
# clientID = "YOUR_CLIENT_ID_HERE"
# userID = "YOUR_USER_ID_HERE"
# XTS_API_BASE_URL = "https://xts-api.trading"
# source = "WEBAPI"

"Note : For dealer credentials add the clientID and for investor client leave the clientID blank"

"""Dealer credentials"""
API_KEY = "096328d98d30f4c551c503"
API_SECRET = "Letp625#gV"
clientID = "ATHARVA1"
userID = ""
XTS_API_BASE_URL = "https://developers.symphonyfintech.in"
source = "WEBAPI"

"""Investor client credentials"""
# API_KEY = "431c75e076e238bdff8176"
# API_SECRET = "Ieil074#FH"
# clientID = "RUCHA"
# XTS_API_BASE_URL = "https://developers.symphonyfintech.in"
# source = "WEBAPI"





"""Make XTSConnect object by passing your interactive API appKey, secretKey and source"""
xt = XTSConnect(API_KEY, API_SECRET, source)

"""Using the xt object we created call the interactive login Request"""
response = xt.interactive_login()
print("Login: ", response)





# ============================================================================
# USER APIs
# ============================================================================
"""Get Profile Request"""
response = xt.get_profile(clientID=userID)
print("Profile: ", response)

"""Get Balance Request"""
response = xt.get_balance(clientID=clientID)
print("Balance: ", response)

"""Order book Request"""
response = xt.get_order_book(clientID)
print("Order Book: ", response)

# extracting the order id from response
OrderID = None
if response['type'] != 'error' and response.get('result'):
    OrderID = response['result'][0]['AppOrderID'] if response['result'] else None


appOrderID = OrderID


# ============================================================================
# ORDER APIs
# ============================================================================

def place_order(exchangeSegment: str,exchangeInstrumentID: int,
               productType: str, orderType: str, orderSide: str,
               timeInForce: str, disclosedQuantity: int, orderQuantity: int,
               limitPrice: float = 0.0, stopPrice: float = 0.0,
               apiOrderSource: str = "", orderUniqueIdentifier: str = "",
               clientID: str = "") -> Dict[str, Any]:
    """
    Place Order - Submit new order to exchange
    
    Request Parameters:
      
        exchangeSegment (str): Exchange segment (NSECM, NSEFO, NSECD, BSECM, BSEFO, BSECD)
        exchangeInstrumentID (int): Exchange instrument token
        productType (str): Product type (MIS, CNC, NRML, CO)
        orderType (str): Order type (Market, Limit, StopMarket, StopLimit)
        orderSide (str): Order direction (BUY, SELL)
        timeInForce (str): Order validity (DAY, IOC)
        disclosedQuantity (int): Quantity visible to market
        orderQuantity (int): Total order quantity
        limitPrice (float, optional): Limit price (default: 0.0)
        stopPrice (float, optional): Stop price (default: 0.0)
        apiOrderSource (str, optional): Custom order source (default: "")
        orderUniqueIdentifier (str, optional): Unique order reference (default: "")
        clientID (str, optional): Client ID for dealer (default: "")
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0001",
            "description": "Order placed successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "orderStatus": "New",
                "exchangeOrderID": "600000000123456",
                "filledQuantity": 0,
                "remainingQuantity": 10,
                "averagePrice": 0,
                "totalValue": 0
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "insufficient-margin",
            "description": "Not enough margin available"
        }
    
    Example:
        >>> response = place_order(
        ...     token=token,
        ...     exchangeSegment="NSECM",
        ...     exchangeInstrumentID=2885,
        ...     productType="MIS",
        ...     orderType="Market",
        ...     orderSide="BUY",
        ...     timeInForce="DAY",
        ...     disclosedQuantity=0,
        ...     orderQuantity=10,
        ...     limitPrice=0,
        ...     stopPrice=0,
        ...     orderUniqueIdentifier="454845",
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Place Order: ", response)
    """
    
    # Map string parameters to xt constants
    exchange_map = {
        "NSECM": xt.EXCHANGE_NSECM,
        "NSEFO": xt.EXCHANGE_NSEFO,
        "NSECD": xt.EXCHANGE_NSECD,
        "BSECM": xt.EXCHANGE_BSECM,
        "BSEFO": xt.EXCHANGE_BSEFO,
        "BSECD": xt.EXCHANGE_BSECD,
    }
    product_map = {
        "MIS": xt.PRODUCT_MIS,
        "CNC": xt.PRODUCT_CNC,
        "NRML": xt.PRODUCT_NRML,
        "CO": xt.PRODUCT_CO,
    }
    order_type_map = {
        "Market": xt.ORDER_TYPE_MARKET,
        "Limit": xt.ORDER_TYPE_LIMIT,
        "StopMarket": xt.ORDER_TYPE_STOPMARKET,
        "StopLimit": xt.ORDER_TYPE_STOPLIMIT,
    }
    order_side_map = {
        "BUY": xt.TRANSACTION_TYPE_BUY,
        "SELL": xt.TRANSACTION_TYPE_SELL,
    }
    validity_map = {
        "DAY": xt.VALIDITY_DAY,
        "IOC": xt.VALIDITY_IOC,
    }

    """Place Order Request"""
    response = xt.place_order(
        exchangeSegment=exchange_map.get(exchangeSegment, xt.EXCHANGE_NSECM),
        exchangeInstrumentID=exchangeInstrumentID,
        productType=product_map.get(productType, xt.PRODUCT_MIS),
        orderType=order_type_map.get(orderType, xt.ORDER_TYPE_MARKET),
        orderSide=order_side_map.get(orderSide, xt.TRANSACTION_TYPE_BUY),
        timeInForce=validity_map.get(timeInForce, xt.VALIDITY_DAY),
        disclosedQuantity=disclosedQuantity,
        orderQuantity=orderQuantity,
        limitPrice=limitPrice,
        stopPrice=stopPrice,
        apiOrderSource=apiOrderSource,
        orderUniqueIdentifier=orderUniqueIdentifier,
        clientID=clientID)

    print("Place Order: ", response)
    return response




def modify_order( appOrderID: str,
                modifiedProductType: Optional[str] = None,
                modifiedOrderType: Optional[str] = None,
                modifiedOrderQuantity: Optional[int] = None,
                modifiedDisclosedQuantity: Optional[int] = None,
                modifiedLimitPrice: Optional[float] = None,
                modifiedStopPrice: Optional[float] = None,
                modifiedTimeInForce: Optional[str] = None,
                orderUniqueIdentifier: str = "",
                clientID: str = "") -> Dict[str, Any]:
    """
    Modify Order - Update existing order parameters
    
    Request Parameters:
      
        appOrderID (str): Order ID to modify
        modifiedProductType (str, optional): New product type
        modifiedOrderType (str, optional): New order type
        modifiedOrderQuantity (int, optional): New quantity
        modifiedDisclosedQuantity (int, optional): New disclosed quantity
        modifiedLimitPrice (float, optional): New limit price
        modifiedStopPrice (float, optional): New stop price
        modifiedTimeInForce (str, optional): New validity (DAY, IOC)
        orderUniqueIdentifier (str, optional): Unique order reference
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0002",
            "description": "Order modified successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "modificationTime": "2024-01-15T10:30:45.123Z",
                "orderStatus": "Modified"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "order-not-found",
            "description": "Order does not exist"
        }
    
    Example:
        >>> response = modify_order(
        ...     token=token,
        ...     appOrderID="220422000000062",
        ...     modifiedOrderQuantity=8,
        ...     modifiedLimitPrice=1405,
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Modify Order: ", response)
    """
  
    
    
    # Map string parameters to xt constants
    product_map = {
        "MIS": xt.PRODUCT_MIS,
        "CNC": xt.PRODUCT_CNC,
        "NRML": xt.PRODUCT_NRML,
        "CO": xt.PRODUCT_CO,
    }
    order_type_map = {
        "Market": xt.ORDER_TYPE_MARKET,
        "Limit": xt.ORDER_TYPE_LIMIT,
        "StopMarket": xt.ORDER_TYPE_STOPMARKET,
        "StopLimit": xt.ORDER_TYPE_STOPLIMIT,
    }
    validity_map = {
        "DAY": xt.VALIDITY_DAY,
        "IOC": xt.VALIDITY_IOC,
    }

    """Modify Order Request"""
    response = xt.modify_order(
        appOrderID=appOrderID,
        modifiedProductType=product_map.get(modifiedProductType) if modifiedProductType else None,
        modifiedOrderType=order_type_map.get(modifiedOrderType) if modifiedOrderType else None,
        modifiedOrderQuantity=modifiedOrderQuantity,
        modifiedDisclosedQuantity=modifiedDisclosedQuantity,
        modifiedLimitPrice=modifiedLimitPrice,
        modifiedStopPrice=modifiedStopPrice,
        modifiedTimeInForce=validity_map.get(modifiedTimeInForce) if modifiedTimeInForce else None,
        orderUniqueIdentifier=orderUniqueIdentifier,
        clientID=clientID
    )
    print("Modify Order: ", response)
    return response
   
def cancel_order( appOrderID: str,
                orderUniqueIdentifier: str = "",
                clientID: str = "") -> Dict[str, Any]:
    """
    Cancel Order - Cancel an open order
    
    Request Parameters:
      
        appOrderID (str): Order ID to cancel
        orderUniqueIdentifier (str, optional): Unique order reference
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0003",
            "description": "Order cancelled successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "cancellationTime": "2024-01-15T10:35:20.456Z",
                "orderStatus": "Cancelled"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "order-already-filled",
            "description": "Order is already filled"
        }
    
    Example:
        >>> response = cancel_order(
        ...     token=token,
        ...     appOrderID="220422000000062",
        ...     orderUniqueIdentifier="454845",
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Cancel Order: ", response)
    """
    """Cancel Orders Request"""
    response = xt.cancel_order(
        appOrderID=appOrderID,
        orderUniqueIdentifier=orderUniqueIdentifier,
        clientID=clientID)
    print("Cancel Order: ", response)
    return response

def cancelall_order( exchangeSegment: str = "",
                   exchangeInstrumentID: int = 0,
                   clientID: str = "") -> Dict[str, Any]:
    """
    Cancel All Orders - Cancel all open orders
    
    Request Parameters:
        
        exchangeSegment (str, optional): Exchange segment to filter
        exchangeInstrumentID (int, optional): Specific instrument ID to cancel
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0004",
            "description": "All orders cancelled successfully",
            "result": {
                "cancelledOrderCount": 5,
                "failedCount": 0
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "error-code",
            "description": "Error message"
        }
    
    Example:
        >>> response = cancelall_order(
        ...     token=token,
        ...     exchangeSegment="NSECM",
        ...     exchangeInstrumentID=22
        ... )
        >>> print("Cancel all Orders: ", response)
    """
    # Map string parameters to xt constants
    exchange_map = {
        "NSECM": xt.EXCHANGE_NSECM,
        "NSEFO": xt.EXCHANGE_NSEFO,
        "NSECD": xt.EXCHANGE_NSECD,
        "BSECM": xt.EXCHANGE_BSECM,
        "BSEFO": xt.EXCHANGE_BSEFO,
        "BSECD": xt.EXCHANGE_BSECD,
    }

    """Cancel all Orders Request"""
    response = xt.cancelall_order(
        exchangeInstrumentID=exchangeInstrumentID,
        exchangeSegment=exchange_map.get(exchangeSegment) if exchangeSegment else None)
    print("Cancel all Orders: ", response)
    return response

def place_bracketorder( exchangeSegment: str,
                      exchangeInstrumentID: int, orderType: str,
                      orderSide: str, disclosedQuantity: int,
                      orderQuantity: int, limitPrice: float,
                      squarOff: float, stopLossPrice: float,
                      trailingStoploss: float = 0, isProOrder: bool = False,
                      apiOrderSource: str = "",
                      orderUniqueIdentifier: str = "",
                      clientID: str = "") -> Dict[str, Any]:
    """
    Place Bracket Order - Create order with target and stop-loss
    
    Request Parameters:
        
        exchangeSegment (str): Exchange segment
        exchangeInstrumentID (int): Instrument ID
        orderType (str): Order type (Market, Limit, StopMarket, StopLimit)
        orderSide (str): BUY or SELL
        disclosedQuantity (int): Disclosed quantity
        orderQuantity (int): Total quantity
        limitPrice (float): Limit price
        squarOff (float): Target/profit price
        stopLossPrice (float): Stop loss price
        trailingStoploss (float, optional): Trailing stop loss (default: 0)
        isProOrder (bool, optional): Professional order flag (default: False)
        apiOrderSource (str, optional): Custom order source (default: "")
        orderUniqueIdentifier (str, optional): Unique order reference (default: "")
        clientID (str, optional): Client ID for dealer (default: "")
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0008",
            "description": "Bracket order placed successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "targetAppOrderID": "220422000000063",
                "stopLossAppOrderID": "220422000000064",
                "orderStatus": "Active"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "insufficient-margin",
            "description": "Not enough margin available"
        }
    
    Example:
        >>> response = place_bracketorder(
        ...     token=token,
        ...     exchangeSegment="NSECM",
        ...     exchangeInstrumentID=2885,
        ...     orderType="Market",
        ...     orderSide="BUY",
        ...     disclosedQuantity=0,
        ...     orderQuantity=10,
        ...     limitPrice=59,
        ...     squarOff=1,
        ...     stopLossPrice=1,
        ...     trailingStoploss=1,
        ...     orderUniqueIdentifier="454845"
        ... )
        >>> print("Bracket Order: ", response)
    """
    # Map string parameters to xt constants
    exchange_map = {
        "NSECM": xt.EXCHANGE_NSECM,
        "NSEFO": xt.EXCHANGE_NSEFO,
        "NSECD": xt.EXCHANGE_NSECD,
        "BSECM": xt.EXCHANGE_BSECM,
        "BSEFO": xt.EXCHANGE_BSEFO,
        "BSECD": xt.EXCHANGE_BSECD,
    }
    order_type_map = {
        "Market": xt.ORDER_TYPE_MARKET,
        "Limit": xt.ORDER_TYPE_LIMIT,
        "StopMarket": xt.ORDER_TYPE_STOPMARKET,
        "StopLimit": xt.ORDER_TYPE_STOPLIMIT,
    }
    order_side_map = {
        "BUY": xt.TRANSACTION_TYPE_BUY,
        "SELL": xt.TRANSACTION_TYPE_SELL,
    }

    response = xt.place_bracketorder(
        exchangeSegment=exchange_map.get(exchangeSegment, xt.EXCHANGE_NSECM),
        exchangeInstrumentID=exchangeInstrumentID,
        orderType=order_type_map.get(orderType, xt.ORDER_TYPE_MARKET),
        orderSide=order_side_map.get(orderSide, xt.TRANSACTION_TYPE_BUY),
        disclosedQuantity=disclosedQuantity,
        orderQuantity=orderQuantity,
        limitPrice=limitPrice,
        squarOff=squarOff,
        stopLossPrice=stopLossPrice,
        trailingStoploss=trailingStoploss,
        isProOrder=isProOrder,
        apiOrderSource=apiOrderSource,
        orderUniqueIdentifier=orderUniqueIdentifier
    )
    print("Bracket Order: ", response)
    return response

def modify_bracketorder( appOrderID: str,
                       modifiedTargetPrice: Optional[float] = None,
                       modifiedStopLossPrice: Optional[float] = None,
                       clientID: str = "") -> Dict[str, Any]:
    """
    Modify Bracket Order - Update bracket order target and stop-loss
    
    Request Parameters:
        
        appOrderID (str): Parent bracket order ID
        modifiedTargetPrice (float, optional): New target price
        modifiedStopLossPrice (float, optional): New stop loss price
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0013",
            "description": "Bracket order modified successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "modificationTime": "2024-01-15T10:30:45.123Z",
                "orderStatus": "Modified"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "order-not-found",
            "description": "Order does not exist"
        }
    
    Example:
        >>> response = modify_bracketorder(
        ...     token=token,
        ...     appOrderID="220422000000062",
        ...     modifiedTargetPrice=65.0,
        ...     modifiedStopLossPrice=0.5
        ... )
        >>> print("Modify Bracket Order: ", response)
    """
    """Modify BracketOrder Request"""
    response = xt.modify_order(
        appOrderID=appOrderID,
        modifiedLimitPrice=modifiedTargetPrice,
        modifiedStopPrice=modifiedStopLossPrice,
        clientID=clientID
    )
    print("Modify BracketOrder: ", response)
    return response

def cancel_bracketorder( appOrderID: str,
                       clientID: str = "") -> Dict[str, Any]:
    """
    Cancel Bracket Order - Cancel bracket order and child orders
    
    Request Parameters:
        
        appOrderID (str): Parent bracket order ID
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0009",
            "description": "Bracket order cancelled successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "childOrdersCancelled": 2
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "order-not-found",
            "description": "Order does not exist"
        }
    
    Example:
        >>> response = cancel_bracketorder(token, appOrderID="220422000000062")
        >>> print("Bracket Cancel: ", response)
    """
    """Cancel BracketOrder Request"""
    response = xt.bracketorder_cancel(appOrderID)
    print("Bracket Cancel: ", response)
    return response

def place_cover_order( exchangeSegment: str,
                     exchangeInstrumentID: int, orderSide: str,
                     orderType: str, orderQuantity: int,
                     disclosedQuantity: int, limitPrice: float,
                     stopPrice: float, apiOrderSource: str = "",
                     orderUniqueIdentifier: str = "",
                     clientID: str = "") -> Dict[str, Any]:
    """
    Place Cover Order - Create order with automatic stop-loss
    
    Request Parameters:
        
        exchangeSegment (str): Exchange segment
        exchangeInstrumentID (int): Instrument ID
        orderSide (str): BUY or SELL
        orderType (str): Order type (Market, Limit, StopMarket, StopLimit)
        orderQuantity (int): Order quantity
        disclosedQuantity (int): Disclosed quantity
        limitPrice (float): Limit price
        stopPrice (float): Stop loss price
        apiOrderSource (str, optional): Custom order source (default: "")
        orderUniqueIdentifier (str, optional): Unique order reference (default: "")
        clientID (str, optional): Client ID for dealer (default: "")
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0010",
            "description": "Cover order placed successfully",
            "result": {
                "AppOrderID": "220422000000062",
                "stopLossAppOrderID": "220422000000063",
                "ExitAppOrderID": "220422000000063",
                "status": "Active"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "insufficient-margin",
            "description": "Not enough margin available"
        }
    
    Example:
        >>> response = place_cover_order(
        ...     token=token,
        ...     exchangeSegment="NSECM",
        ...     exchangeInstrumentID=2885,
        ...     orderSide="BUY",
        ...     orderType="Limit",
        ...     orderQuantity=2,
        ...     disclosedQuantity=0,
        ...     limitPrice=1802,
        ...     stopPrice=1899,
        ...     orderUniqueIdentifier="454845",
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Cover Order: ", response)
    """
    # Map string parameters to xt constants
    exchange_map = {
        "NSECM": xt.EXCHANGE_NSECM,
        "NSEFO": xt.EXCHANGE_NSEFO,
        "NSECD": xt.EXCHANGE_NSECD,
        "BSECM": xt.EXCHANGE_BSECM,
        "BSEFO": xt.EXCHANGE_BSEFO,
        "BSECD": xt.EXCHANGE_BSECD,
    }
    order_type_map = {
        "Market": xt.ORDER_TYPE_MARKET,
        "Limit": xt.ORDER_TYPE_LIMIT,
        "StopMarket": xt.ORDER_TYPE_STOPMARKET,
        "StopLimit": xt.ORDER_TYPE_STOPLIMIT,
    }
    order_side_map = {
        "BUY": xt.TRANSACTION_TYPE_BUY,
        "SELL": xt.TRANSACTION_TYPE_SELL,
    }

    response = xt.place_cover_order(
        exchangeSegment=exchange_map.get(exchangeSegment, xt.EXCHANGE_NSECM),
        exchangeInstrumentID=exchangeInstrumentID,
        orderSide=order_side_map.get(orderSide, xt.TRANSACTION_TYPE_BUY),
        orderType=order_type_map.get(orderType, xt.ORDER_TYPE_LIMIT),
        orderQuantity=orderQuantity,
        disclosedQuantity=disclosedQuantity,
        limitPrice=limitPrice,
        stopPrice=stopPrice,
        apiOrderSource=apiOrderSource,
        orderUniqueIdentifier=orderUniqueIdentifier,
        clientID=clientID)
    print("Cover Order:", response)
    return response

def exit_cover_order( appOrderID: str,
                    clientID: str = "") -> Dict[str, Any]:
    """
    Exit Cover Order - Close/exit cover order position
    
    Request Parameters:
        
        appOrderID (str): Cover order ID to exit
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0011",
            "description": "Cover order exited successfully",
            "result": {
                "AppOrderID": "220422000000063",
                "exitTime": "2024-01-15T11:30:45.789Z",
                "status": "Exited"
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "order-not-found",
            "description": "Order does not exist"
        }
    
    Example:
        >>> response = exit_cover_order(token, appOrderID="220422000000063")
        >>> print("Exit Cover Order: ", response)
    """
    response = xt.exit_cover_order(appOrderID=appOrderID, clientID=clientID)
    print("Exit Cover Order:", response)
    return response

def get_order_book( clientID: str = "") -> Dict[str, Any]:
    """
    Get Order Book - Retrieve all orders
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0005",
            "description": "Order book data",
            "result": [
                {
                    "AppOrderID": "220422000000062",
                    "orderStatus": "Filled",
                    "orderType": "Market",
                    "orderSide": "BUY",
                    "exchangeSegment": "NSECM",
                    "instrumentName": "RELIANCE",
                    "quantity": 10,
                    "filledQuantity": 10,
                    "remainingQuantity": 0,
                    "price": 0,
                    "averagePrice": 1405.50,
                    "totalValue": 14055.00,
                    "timestamp": "2024-01-15T10:15:30.123Z"
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_order_book(token, clientID="ATHARVA1")
        >>> print("Order Book: ", response)
    """
    response = xt.get_dealer_orderbook(clientID)
    print("Dealer Order Book: ", response)
    return response

def get_order_history( appOrderID: str,
                     clientID: str = "") -> Dict[str, Any]:
    """
    Get Order History - Retrieve detailed execution history for an order
    
    Request Parameters:
        
        appOrderID (str): Order ID to fetch history
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0006",
            "description": "Order history",
            "result": {
                "AppOrderID": "220422000000062",
                "fills": [
                    {
                        "executionID": "E1234567",
                        "executedPrice": 1405.50,
                        "executedQuantity": 10,
                        "executionTime": "2024-01-15T10:20:15.789Z"
                    }
                ],
                "modifications": [],
                "statusChanges": []
            }
        }
    
    Response (Error - HTTP 404):
        {
            "type": "error",
            "code": "order-not-found",
            "description": "Order not found"
        }
    
    Example:
        >>> response = get_order_history(
        ...     token=token,
        ...     appOrderID="220422000000062",
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Order History: ", response)
    """
    response = xt.get_order_history(appOrderID=appOrderID, clientID=clientID)
    print("Order History: ", response)
    return response

def get_trade( clientID: str = "") -> Dict[str, Any]:
    """
    Get Trade Book - Retrieve all executed trades/fills
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0007",
            "description": "Trade book data",
            "result": [
                {
                    "tradeID": "T1234567",
                    "AppOrderID": "220422000000062",
                    "instrumentName": "RELIANCE",
                    "side": "BUY",
                    "quantity": 10,
                    "price": 1405.50,
                    "tradeValue": 14055.00,
                    "timestamp": "2024-01-15T10:20:15.789Z",
                    "exchangeSegment": "NSECM",
                    "commission": 42.17,
                    "brokerage": 42.17
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_trade(token, clientID="ATHARVA1")
        >>> print("Trade Book: ", response)
    """
    """Get Trade Book Request"""
    response = xt.get_trade(clientID=clientID)
    print("Trade Book: ", response)
    return response






# ============================================================================
# PORTFOLIO APIs
# ============================================================================

def get_holding( clientID: str = "") -> Dict[str, Any]:
    """
    Get Holdings - Retrieve user holdings/portfolio
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0001",
            "description": "Holdings data",
            "result": [
                {"instrumentName": "RELIANCE",
                    "quantity": 100,
                    "averagePrice": 1405.50,
                    "currentPrice": 1450.00,
                    "holdingValue": 145000.00,
                    "unrealizedGains": 4450.00,
                    "collateral": 50000.00
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_holding(token, clientID="ATHARVA1")
        >>> print("Holdings: ", response)
    """
    response = xt.get_holding(clientID=clientID)
    print("Holdings: ", response)
    return response


def get_position_daywise( clientID: str = "") -> Dict[str, Any]:
    """
    Get Position (Day Wise) - Retrieve intraday positions
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0002",
            "description": "Position by day",
            "result": [
                {
                    "instrumentName": "RELIANCE",
                    "quantity": 50,
                    "buyQuantity": 50,
                    "sellQuantity": 0,
                    "buyValue": 70275.00,
                    "sellValue": 0,
                    "unrealizedGains": 2225.00,
                    "netPosition": 50
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_position_daywise(token, clientID="ATHARVA1")
        >>> print("Position by Day: ", response)
    """
    response = xt.get_position_daywise(clientID=clientID)
    print("Position by Day: ", response)
    return response


def get_position_netwise( clientID: str = "") -> Dict[str, Any]:
    """
    Get Position (Net Wise) - Retrieve net positions across days
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0003",
            "description": "Position by net",
            "result": [
                {
                    "instrumentName": "RELIANCE",
                    "quantity": 100,
                    "buyQuantity": 100,
                    "sellQuantity": 0,
                    "buyValue": 140550.00,
                    "sellValue": 0,
                    "unrealizedGains": 4450.00,
                    "netPosition": 100
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_position_netwise(token, clientID="ATHARVA1")
        >>> print("Position by Net: ", response)
    """
    response = xt.get_position_netwise(clientID=clientID)
    print("Position by Net: ", response)
    return response


def convert_position( exchangeSegment: str, exchangeInstrumentID: int,
                    targetQty: int, isDayWise: bool, oldProductType: str,
                    newProductType: str, clientID: str = "") -> Dict[str, Any]:
    """
    Convert Position - Convert position from one product type to another
    
    Request Parameters:
        
        exchangeSegment (str): Exchange segment
        exchangeInstrumentID (int): Exchange instrument ID
        targetQty (int): Target quantity to convert
        isDayWise (bool): Is day wise conversion (True/False)
        oldProductType (str): Current product type (MIS, CNC, NRML, CO)
        newProductType (str): New product type (MIS, CNC, NRML, CO)
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0004",
            "description": "Position converted successfully",
            "result": {
                "status": "Success",
                "conversionTime": "2024-01-15T12:00:00.000Z",
                "oldQuantity": 10,
                "newQuantity": 10
            }
        }
    
    Response (Error - HTTP 400):
        {
            "type": "error",
            "code": "invalid-position",
            "description": "Cannot convert position"
        }
    
    Example:
        >>> response = convert_position(
        ...     token=token,
        ...     exchangeSegment="NSECM",
        ...     exchangeInstrumentID=2885,
        ...     targetQty=10,
        ...     isDayWise=True,
        ...     oldProductType="MIS",
        ...     newProductType="NRML",
        ...     clientID="ATHARVA1"
        ... )
        >>> print("Position Convert: ", response)
    """
    # Map string parameters to xt constants
    exchange_map = {
        "NSECM": xt.EXCHANGE_NSECM,
        "NSEFO": xt.EXCHANGE_NSEFO,
        "NSECD": xt.EXCHANGE_NSECD,
        "BSECM": xt.EXCHANGE_BSECM,
        "BSEFO": xt.EXCHANGE_BSEFO,
        "BSECD": xt.EXCHANGE_BSECD,
    }
    product_map = {
        "MIS": xt.PRODUCT_MIS,
        "CNC": xt.PRODUCT_CNC,
        "NRML": xt.PRODUCT_NRML,
        "CO": xt.PRODUCT_CO,
    }

    response = xt.convert_position(
        exchangeSegment=exchange_map.get(exchangeSegment, xt.EXCHANGE_NSECM),
        exchangeInstrumentID=exchangeInstrumentID,
        targetQty=targetQty,
        isDayWise=isDayWise,
        oldProductType=product_map.get(oldProductType, xt.PRODUCT_MIS),
        newProductType=product_map.get(newProductType, xt.PRODUCT_NRML),
        clientID=clientID)
    print("Position Convert: ", response)
    return response


def get_dealerposition_daywise( clientID: str = "") -> Dict[str, Any]:
    """
    Get Dealer Position (Day Wise) - Retrieve dealer's intraday positions
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0005",
            "description": "Dealer position by day",
            "result": [
                {
                    "instrumentName": "RELIANCE",
                    "quantity": 50,
                    "buyQuantity": 50,
                    "sellQuantity": 0,
                    "buyValue": 70275.00,
                    "sellValue": 0,
                    "unrealizedGains": 2225.00,
                    "netPosition": 50
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_dealerposition_daywise(token, clientID="ATHARVA1")
        >>> print("Dealer Position by Day: ", response)
    """
    response = xt.get_dealerposition_netwise(clientID=clientID)
    print("Dealer Position by Day: ", response)
    return response


def get_dealerposition_netwise( clientID: str = "") -> Dict[str, Any]:
    """
    Get Dealer Position (Net Wise) - Retrieve dealer's net positions
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-portfolio-0006",
            "description": "Dealer position by net",
            "result": [
                {
                    "instrumentName": "RELIANCE",
                    "quantity": 100,
                    "buyQuantity": 100,
                    "sellQuantity": 0,
                    "buyValue": 140550.00,
                    "sellValue": 0,
                    "unrealizedGains": 4450.00,
                    "netPosition": 100
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_dealerposition_netwise(token, clientID="ATHARVA1")
        >>> print("Dealer Position by Net: ", response)
    """
    response = xt.get_dealerposition_daywise(clientID=clientID)
    print("Dealer Position by Net: ", response)
    return response


def get_dealer_orderbook( clientID: str = "") -> Dict[str, Any]:
    """
    Get Dealer Order Book - Retrieve all dealer orders
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0012",
            "description": "Dealer order book data",
            "result": [
                {
                    "AppOrderID": "220422000000062",
                    "orderStatus": "Filled",
                    "orderType": "Market",
                    "orderSide": "BUY",
                    "exchangeSegment": "NSECM",
                    "instrumentName": "RELIANCE",
                    "quantity": 10,
                    "filledQuantity": 10,
                    "remainingQuantity": 0,
                    "price": 0,
                    "averagePrice": 1405.50,
                    "totalValue": 14055.00,
                    "timestamp": "2024-01-15T10:15:30.123Z"
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_dealer_orderbook(token, clientID="ATHARVA1")
        >>> print("Dealer Order Book: ", response)
    """
   
    response = xt.get_dealer_orderbook(clientID)
    print("Dealer Order Book: ", response)
    return response


def get_dealer_tradebook( clientID: str = "") -> Dict[str, Any]:
    """
    Get Dealer Trade Book - Retrieve all dealer executed trades
    
    Request Parameters:
        
        clientID (str, optional): Client ID for dealer
    
    Response (Success - HTTP 200):
        {
            "type": "success",
            "code": "s-order-0014",
            "description": "Dealer trade book data",
            "result": [
                {
                    "tradeID": "T1234567",
                    "AppOrderID": "220422000000062",
                    "instrumentName": "RELIANCE",
                    "side": "BUY",
                    "quantity": 10,
                    "price": 1405.50,
                    "tradeValue": 14055.00,
                    "timestamp": "2024-01-15T10:20:15.789Z",
                    "exchangeSegment": "NSECM",
                    "commission": 42.17,
                    "brokerage": 42.17
                }
            ]
        }
    
    Response (Error - HTTP 401):
        {
            "type": "error",
            "code": "unauthorized",
            "description": "Invalid token"
        }
    
    Example:
        >>> response = get_dealer_tradebook(token, clientID="ATHARVA1")
        >>> print("Dealer Trade Book: ", response)
    """


    """Get Dealer Trade Book Request"""
    response = xt.get_dealer_tradebook(clientID=clientID)
    print("Dealer Trade Book: ", response)
    return response





"""Interactive logout Request"""
response = xt.interactive_logout(clientID=clientID)
print("Interactive Logout: ", response)

