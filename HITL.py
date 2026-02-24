import os
import re
from dotenv import load_dotenv
from typing import Dict, List, Tuple

load_dotenv()

# ------------------ MEMORY ------------------
class UserPortfolio:
    def __init__(self):
        self.portfolio: Dict[str, int] = {}  # {symbol: quantity}
        self.purchase_history: List[Dict] = []  # List of purchase records

    def add_purchase(self, symbol: str, quantity: int, total_price: float):
        """Add a purchase to the portfolio and history."""
        symbol = symbol.upper()
        self.portfolio[symbol] = self.portfolio.get(symbol, 0) + quantity
        self.purchase_history.append({
            'symbol': symbol,
            'quantity': quantity,
            'total_price': total_price
        })

    def get_portfolio_value(self) -> float:
        """Calculate current value of the portfolio."""
        return sum(
            quantity * get_stock_price(symbol)
            for symbol, quantity in self.portfolio.items()
        )

# Global memory
user_portfolio = UserPortfolio()

# ------------------ TOOLS ------------------
def get_stock_price(symbol: str) -> float:
    """Return the current stock price for a given stock symbol."""
    prices = {
        "MSFT": 200.3,
        "AAPL": 100.4,
        "AMZN": 150.0,
        "RIL": 87.6
    }
    return prices.get(symbol.upper(), 0.0)

def buy_stocks(symbol: str, quantity: int) -> str:
    """Buy stocks and update portfolio."""
    price = get_stock_price(symbol)
    total_price = price * quantity
    decision = input(f"Approve buying {quantity} {symbol} shares for ${total_price:.2f}? (yes/no): ")
    if decision.lower() == "yes":
        user_portfolio.add_purchase(symbol, quantity, total_price)
        return f"✅ You bought {quantity} shares of {symbol} for ${total_price:.2f}."
    return "❌ Buying declined."

# ------------------ INPUT PARSING ------------------
def extract_symbols_and_quantities(text: str) -> List[Tuple[str, int]]:
    """Extract stock symbols and quantities from user input."""
    # Regex to match patterns like "buy 2 RIL" or "price of AAPL"
    matches = re.findall(r'(?:buy|price of)\s+(\d+)?\s*([A-Za-z]{1,5})', text, re.IGNORECASE)
    if not matches:
        # Fallback: Extract standalone symbols
        matches = re.findall(r'\b([A-Za-z]{1,5})\b', text, re.IGNORECASE)
        matches = [('1', symbol) for symbol in matches]  # Default quantity = 1
    
    results = []
    for quantity, symbol in matches:
        try:
            qty = int(quantity) if quantity else 1  # Default to 1 if quantity is empty
            results.append((symbol.upper(), qty))
        except ValueError:
            results.append((symbol.upper(), 1))  # Fallback to quantity 1 if conversion fails
    
    return results

# ------------------ MAIN CHATBOT ------------------
def chatbot():
    """Stock trading assistant with memory."""
    print("Stock Trading Assistant (type 'quit' to exit)")
    print("Available commands:")
    print("- 'What is the price of SYMBOL?'")
    print("- 'Buy QUANTITY SYMBOL'")
    print("- 'Show portfolio'")
    print("- 'Show history'")
    
    while True:
        try:
            user_input = input("You: ").strip()
            if user_input.lower() == 'quit':
                break
                
            if "price" in user_input.lower():
                # Handle price check
                purchases = extract_symbols_and_quantities(user_input)
                if not purchases:
                    print("Assistant: Please specify a valid stock symbol.")
                    continue
                symbol = purchases[0][0]
                if symbol not in {"MSFT", "AAPL", "AMZN", "RIL"}:
                    print(f"Assistant: Sorry, I don't have data for {symbol}.")
                    continue
                price = get_stock_price(symbol)
                print(f"Assistant: The current price of {symbol} is ${price:.2f}")
                
            elif "buy" in user_input.lower():
                # Handle buy request
                purchases = extract_symbols_and_quantities(user_input)
                if not purchases:
                    print("Assistant: Please specify valid stock symbols and quantities.")
                    continue
                for symbol, quantity in purchases:
                    if symbol not in {"MSFT", "AAPL", "AMZN", "RIL"}:
                        print(f"Assistant: Sorry, I don't have data for {symbol}.")
                        continue
                    result = buy_stocks(symbol, quantity)
                    print(f"Assistant: {result}")
            
            elif "portfolio" in user_input.lower():
                # Show portfolio
                if not user_portfolio.portfolio:
                    print("Assistant: Your portfolio is empty.")
                else:
                    print("Assistant: Your portfolio:")
                    for symbol, quantity in user_portfolio.portfolio.items():
                        price = get_stock_price(symbol)
                        value = price * quantity
                        print(f"- {quantity} shares of {symbol} (Current value: ${value:.2f})")
                    print(f"Total portfolio value: ${user_portfolio.get_portfolio_value():.2f}")
            
            elif "history" in user_input.lower():
                # Show purchase history
                if not user_portfolio.purchase_history:
                    print("Assistant: No purchase history yet.")
                else:
                    print("Assistant: Your purchase history:")
                    for idx, purchase in enumerate(user_portfolio.purchase_history, 1):
                        print(f"{idx}. Bought {purchase['quantity']} {purchase['symbol']} for ${purchase['total_price']:.2f}")
                
            else:
                # Handle ambiguous inputs
                purchases = extract_symbols_and_quantities(user_input)
                if purchases:
                    symbol = purchases[0][0]
                    if symbol in {"MSFT", "AAPL", "AMZN", "RIL"}:
                        price = get_stock_price(symbol)
                        print(f"Assistant: The current price of {symbol} is ${price:.2f}")
                    else:
                        print(f"Assistant: Sorry, I don't have data for {symbol}.")
                else:
                    print("Assistant: I can help with:")
                    print("- Stock price checks ('price of SYMBOL')")
                    print("- Purchasing stocks ('buy QUANTITY SYMBOL')")
                    print("- Viewing your portfolio ('show portfolio')")
                    print("- Viewing purchase history ('show history')")
                    
        except KeyboardInterrupt:
            print("Goodbye!")
            break
        except Exception as e:
            print(f"Error: {str(e)}")

if __name__ == "__main__":
    chatbot()