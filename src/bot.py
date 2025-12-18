import logging
import os
import html
from typing import Dict, List, Any

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
)
from database import Database
from logic import calculate_settlements

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Conversation states
ASK_TOTAL = 1
MANAGE_PEOPLE = 2
ASK_PERSON_AMOUNT = 3
EDIT_NAME = 4
EDIT_AMOUNT = 5

db = Database()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a message when the command /start is issued."""
    user = update.effective_user
    await db.get_or_create_profile(user.id, user.username or "", user.first_name)
    await update.message.reply_html(
        f"👋 <b>Welcome, {user.mention_html()}!</b>\n\n"
        "I'm here to help you split bills effortlessly.\n\n"
        "<b>🚀 Quick Start:</b>\n"
        "1️⃣ <b>Create a group:</b> Type <code>/newgroup Trip</code>\n"
        "2️⃣ <b>Add expenses:</b> I'll guide you to add people and costs.\n"
        "3️⃣ <b>Settle up:</b> See exactly who owes whom!\n\n"
        "<b>📂 Manage:</b>\n"
        "Use /groups to view your groups, edit people, or delete them."
    )


async def list_groups(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all groups the user is in."""
    user = update.effective_user
    await db.get_or_create_profile(user.id, user.username or "", user.first_name)
    
    groups = await db.get_user_groups(user.id)
    
    if not groups:
        if update.effective_message:
            await update.effective_message.reply_text("You haven't joined any groups yet. To create one, use /newgroup <group_name>")
        return

    
    keyboard = []
    for g in groups:
        keyboard.append([InlineKeyboardButton(g['name'], callback_data=f"group_{g['id']}")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    if update.effective_message:
        await update.effective_message.reply_text("Select a group to manage:", reply_markup=reply_markup)


async def group_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle group selection from inline keyboard."""
    query = update.callback_query
    await query.answer()

    if not query.data.startswith("group_"):
        return

    group_id = query.data.split("_")[1]
    group = await db.get_group(group_id)
    
    if not group:
        await query.edit_message_text("Group not found.")
        return

    # Get details
    summary_list = await db.get_group_expenses_summary(group_id)
    total_spent = sum(p['paid'] for p in summary_list)
    settlements = calculate_settlements(summary_list)
    
    settlement_text = html.escape("\n".join(settlements)) if settlements else "No debts calculated."
    group_name = html.escape(group['name'])
    
    text = (
        f"<b>Group: {group_name}</b>\n"
        f"Total Logged: ${total_spent:.2f}\n\n"
        f"<b>Current Split:</b>\n"
    )
    for p in summary_list:
        text += f"- {html.escape(p['name'])}: ${p['paid']:.2f}\n"
    
    text += f"\n<b>Settlements:</b>\n{settlement_text}"
    
    keyboard = [
        [InlineKeyboardButton("Add Participant / Expense", callback_data=f"add_{group_id}")],
        [InlineKeyboardButton("People", callback_data=f"people_{group_id}"), InlineKeyboardButton("Delete Group", callback_data=f"delgroup_{group_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text=text, reply_markup=reply_markup, parse_mode="HTML")

# --- Conversation Flow for Creating/Editing Group ---

async def new_group_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the group creation flow."""
    user = update.effective_user
    await db.get_or_create_profile(user.id, user.username or "", user.first_name)

    if not context.args:
        await update.message.reply_text("Please provide a group name: /newgroup Dinner")
        return ConversationHandler.END
    
    group_name = " ".join(context.args)
    group = await db.create_group(group_name, user.id)
    
    if not group:
        await update.message.reply_text("Failed to create group. Please try again.")
        return ConversationHandler.END

    context.user_data['group_id'] = group['id']
    context.user_data['group_name'] = group_name
    
    await update.message.reply_html(
        f"Created group '<b>{html.escape(group_name)}</b>'.\n"
        "Please write how much was spent in total (e.g., 74). This is for your reference only."
    )

    return ASK_TOTAL

async def receive_total(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Store total amount and ask for participants."""
    text = update.message.text
    try:
        total = float(text)
        context.user_data['total_spent'] = total
    except ValueError:
        await update.message.reply_text("Please enter a valid number for the total amount.")
        return ASK_TOTAL
    
    await update.message.reply_text(
        f"Target Total: ${total:.2f}.\n"
        "Please add a person to the group using /add <name>\n"
        "Example: /add Alex"
    )
    return MANAGE_PEOPLE

async def add_choice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle the 'Add Participant' button click from dashboard."""
    query = update.callback_query
    await query.answer()
    
    group_id = query.data.split("_")[1]
    group = await db.get_group(group_id)
    if not group:
        await query.edit_message_text("Group not found.")
        return ConversationHandler.END

    context.user_data['group_id'] = group['id']
    context.user_data['group_name'] = group['name']
    
    # We skip ASK_TOTAL since we are editing
    # Retrieve current total from DB (sum of expenses)
    summary_list = await db.get_group_expenses_summary(group_id)
    context.user_data['total_spent'] = sum(p['paid'] for p in summary_list) # Just show current total
    
    await query.message.reply_text(
        f"Managing '{group['name']}'.\n"
        "Use /add <name> to add a person or expense."
    )
    return MANAGE_PEOPLE

async def add_participant_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle /add <name> command."""
    if not context.args:
        await update.message.reply_text("Please provide a name: /add Alex")
        return MANAGE_PEOPLE
    
    name = " ".join(context.args)
    context.user_data['current_person_name'] = name
    
    await update.message.reply_text(f"How much did {name} spend?")
    return ASK_PERSON_AMOUNT

async def receive_person_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Store person's spend and add to database."""
    text = update.message.text
    try:
        amount = float(text)
    except ValueError:
        await update.message.reply_text("Please enter a valid number.")
        return ASK_PERSON_AMOUNT

    group_id = context.user_data['group_id']
    name = context.user_data['current_person_name']
    
    # Check if participant exists, otherwise create
    participants = await db.get_group_participants(group_id)
    existing = next((p for p in participants if p['name'].lower() == name.lower()), None)
    
    if existing:
        participant = existing
        if amount > 0:
             await db.add_expense(participant['id'], amount, "Additional Expense")
    else:
        participant = await db.add_participant(group_id, name)
        if amount > 0:
            await db.add_expense(participant['id'], amount, "Initial Expense")

    # Refresh summary
    summary_list = await db.get_group_expenses_summary(group_id)
    total_added = sum(p['paid'] for p in summary_list)
    target_total = context.user_data.get('total_spent', 0)
    
    settlements = calculate_settlements(summary_list)
    settlement_text = html.escape("\n".join(settlements)) if settlements else "No debts calculated."
    
    escaped_name = html.escape(name)
    
    msg = (
        f"Updated <b>{escaped_name}</b> (Total: ${amount:.2f} this entry).\n"
        f"Group Total: ${total_added:.2f}\n\n"
        f"<b>Current Split:</b>\n"
    )
    for p in summary_list:
        msg += f"- {html.escape(p['name'])}: ${p['paid']:.2f}\n"
        
    msg += f"\n<b>Settlements:</b>\n{settlement_text}\n\n"
    msg += "Use /add &lt;name&gt; for more, or /done to finish."
    
    await update.message.reply_html(msg)

    return MANAGE_PEOPLE

async def finish_group(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Finalize the group."""
    group_name = context.user_data.get('group_name', 'Group')
    await update.message.reply_text(f"Detailed saved for group '{group_name}'. Use /groups to manage it later.")
    return ConversationHandler.END

async def delete_group_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    group_id = query.data.split("_")[1]
    
    await db.delete_group(group_id)
    await query.message.reply_text("Group deleted.")
    # Return to groups list logic if we could, but simple text is fine for now
    await list_groups(update, context)

async def show_people_list(query, group_id: str) -> None:
    participants = await db.get_group_participants(group_id)
    keyboard = []
    for p in participants:
         # Shortened callback data: part_<p_id>
         keyboard.append([InlineKeyboardButton(p['name'], callback_data=f"part_{p['id']}")])
    
    keyboard.append([InlineKeyboardButton("<< Back", callback_data=f"group_{group_id}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text("Select a participant to manage:", reply_markup=reply_markup)

async def people_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    group_id = query.data.split("_")[1]
    await show_people_list(query, group_id)


async def participant_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    # data: part_<p_id>
    parts = query.data.split("_")
    p_id = parts[1]
    
    participant = await db.get_participant(p_id)
    if not participant:
        await query.edit_message_text("Participant not found.")
        return

    g_id = participant['group_id']
    text = f"Managing <b>{html.escape(participant['name'])}</b>"
    
    keyboard = [
        [InlineKeyboardButton("Edit Name", callback_data=f"editname_{p_id}")],
        [InlineKeyboardButton("Set Amount", callback_data=f"editamount_{p_id}")],
        [InlineKeyboardButton("Remove", callback_data=f"rmpart_{p_id}")],
        [InlineKeyboardButton("<< Back", callback_data=f"people_{g_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="HTML")

async def remove_participant_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    p_id = parts[1]
    
    # Get group ID before deletion to return to it
    participant = await db.get_participant(p_id)
    if not participant:
        await query.edit_message_text("Participant not found.")
        return
    g_id = participant['group_id']
    
    await db.delete_participant(p_id)
    
    # Return to people list
    await show_people_list(query, g_id)


async def ask_edit_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    p_id = parts[1]
    
    participant = await db.get_participant(p_id)
    if not participant:
        await query.edit_message_text("Participant not found.")
        return ConversationHandler.END

    context.user_data['edit_p_id'] = p_id
    context.user_data['edit_g_id'] = participant['group_id']
    
    await query.message.reply_text("Enter the new name:")
    return EDIT_NAME

async def receive_edit_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    new_name = update.message.text
    p_id = context.user_data['edit_p_id']
    await db.update_participant_name(p_id, new_name)
    
    await update.message.reply_text(f"Name updated to {new_name}.")
    return ConversationHandler.END

async def ask_edit_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    p_id = parts[1]

    participant = await db.get_participant(p_id)
    if not participant:
        await query.edit_message_text("Participant not found.")
        return ConversationHandler.END

    context.user_data['edit_p_id'] = p_id
    context.user_data['edit_g_id'] = participant['group_id']
    
    await query.message.reply_text("Enter the new total amount spent:")
    return EDIT_AMOUNT


async def receive_edit_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    try:
        amount = float(text)
    except ValueError:
        await update.message.reply_text("Invalid amount.")
        return EDIT_AMOUNT
        
    p_id = context.user_data['edit_p_id']
    await db.update_participant_spending(p_id, amount)
    
    await update.message.reply_text(f"Spending updated to ${amount:.2f}.")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel the conversation."""
    await update.message.reply_text("Cancelled.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(msg="Exception while handling an update:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text("An error occurred. Please try again later.")

async def post_init(application: Application) -> None:
    """Set up the bot's commands menu."""
    await application.bot.delete_my_commands()
    commands = [
        BotCommand("start", "Welcome & Help"),
        BotCommand("newgroup", "Create a new group"),
        BotCommand("groups", "Manage your groups"),
    ]
    await application.bot.set_my_commands(commands)


def get_application():

    token = os.environ.get("TOKEN")
    application = Application.builder().token(token).post_init(post_init).build()

    
    application.add_error_handler(error_handler)

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("groups", list_groups))
    application.add_handler(CallbackQueryHandler(group_dashboard, pattern="^group_"))
    application.add_handler(CallbackQueryHandler(delete_group_handler, pattern="^delgroup_"))
    application.add_handler(CallbackQueryHandler(people_dashboard, pattern="^people_"))
    application.add_handler(CallbackQueryHandler(participant_dashboard, pattern="^part_"))
    application.add_handler(CallbackQueryHandler(remove_participant_handler, pattern="^rmpart_"))

    # Guide Conversation
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("newgroup", new_group_start),
            CallbackQueryHandler(add_choice_handler, pattern="^add_"),
            CallbackQueryHandler(ask_edit_name, pattern="^editname_"),
            CallbackQueryHandler(ask_edit_amount, pattern="^editamount_")
        ],
        states={
            ASK_TOTAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_total)],
            MANAGE_PEOPLE: [
                CommandHandler("add", add_participant_command),
                CommandHandler("done", finish_group)
            ],
            ASK_PERSON_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_person_amount)],
            EDIT_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_edit_name)],
            EDIT_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_edit_amount)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )
    application.add_handler(conv_handler)

    return application


