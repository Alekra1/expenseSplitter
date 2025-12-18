from bot import get_application

def main():
    """Start the bot."""
    application = get_application()
    print("Bot is starting...")
    application.run_polling()

if __name__ == "__main__":
    main()
