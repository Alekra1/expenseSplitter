import os
from dotenv import load_dotenv
from supabase import create_client, Client
from typing import List, Dict, Any, Optional
from uuid import UUID

load_dotenv()

class Database:
    def __init__(self):
        url: str = os.environ.get("SUPABASE_URL")
        key: str = os.environ.get("SUPABASE_KEY")
        self.supabase: Client = create_client(url, key)

    async def get_group(self, group_id: str) -> Dict[str, Any]:
        """Gets a group by ID."""
        result = self.supabase.table("groups").select("*").eq("id", group_id).execute()
        return result.data[0] if result.data else {}

    async def get_or_create_profile(self, user_id: int, username: str, first_name: str) -> Dict[str, Any]:

        """Gets or creates a user profile."""
        data = {
            "id": user_id,
            "username": username,
            "first_name": first_name
        }
        result = self.supabase.table("profiles").upsert(data).execute()
        return result.data[0] if result.data else {}

    async def create_group(self, name: str, creator_id: int) -> Dict[str, Any]:
        """Creates a new expense group and adds the creator as a member."""
        group_data = {
            "name": name,
            "created_by": creator_id
        }
        group_result = self.supabase.table("groups").insert(group_data).execute()
        if not group_result.data:
            return {}
        
        group = group_result.data[0]
        # Add creator as a member
        self.supabase.table("group_members").insert({
            "group_id": group["id"],
            "user_id": creator_id
        }).execute()
        
        return group

    async def get_user_groups(self, user_id: int) -> List[Dict[str, Any]]:
        """Lists all groups a user is a member of."""
        result = self.supabase.table("group_members") \
            .select("groups(*)") \
            .eq("user_id", user_id) \
            .execute()
        return [item["groups"] for item in result.data] if result.data else []

    async def add_participant(self, group_id: str, name: str, user_id: int = None) -> Dict[str, Any]:
        """Adds a participant to a group."""
        data = {
            "group_id": group_id,
            "name": name,
            "user_id": user_id
        }
        result = self.supabase.table("participants").insert(data).execute()
        return result.data[0] if result.data else {}

    async def get_group_participants(self, group_id: str) -> List[Dict[str, Any]]:
        """Gets all participants of a group."""
        result = self.supabase.table("participants").select("*").eq("group_id", group_id).execute()
        return result.data if result.data else []

    async def add_expense(self, participant_id: str, amount: float, description: str = "Expense") -> Dict[str, Any]:
        """Records a new expense for a participant."""
        expense_data = {
            "participant_id": participant_id,
            "total_amount": amount,
            "description": description
        }
        result = self.supabase.table("expenses").insert(expense_data).execute()
        return result.data[0] if result.data else {}

    async def delete_group(self, group_id: str) -> None:
        """Deletes a group and all associated data."""
        # Due to cascade constraints, we might just need to delete the group
        # But safest is to delete participants first if no cascade is set up in SQL
        # Assuming we defined cascade in SQL, specific deletions might not be needed
        # However, looking at migration, we didn't explicitly set ON DELETE CASCADE for everything
        # So manual cleanup is safer.
        self.supabase.table("expenses").delete().eq("group_id", group_id).execute()

        self.supabase.table("participants").delete().eq("group_id", group_id).execute()
        self.supabase.table("group_members").delete().eq("group_id", group_id).execute()
        self.supabase.table("groups").delete().eq("id", group_id).execute()

    async def get_participant(self, participant_id: str) -> Dict[str, Any]:
        result = self.supabase.table("participants").select("*").eq("id", participant_id).execute()
        return result.data[0] if result.data else {}

    async def delete_participant(self, participant_id: str) -> None:
        """Deletes a participant and their expenses."""
        self.supabase.table("expenses").delete().eq("participant_id", participant_id).execute()

        self.supabase.table("participants").delete().eq("id", participant_id).execute()

    async def update_participant_name(self, participant_id: str, new_name: str) -> None:
        """Updates a participant's name."""
        self.supabase.table("participants").update({"name": new_name}).eq("id", participant_id).execute()

    async def update_participant_spending(self, participant_id: str, new_amount: float) -> None:
        """Updates a participant's spending by overwriting with a single entry."""
        # Delete existing expenses
        self.supabase.table("expenses").delete().eq("participant_id", participant_id).execute()

        
        if new_amount > 0:
            participant = await self.get_participant(participant_id)
            if participant:
                await self.add_expense(participant_id, new_amount, "Corrected Total")

    async def get_group_expenses_summary(self, group_id: str) -> List[Dict[str, Any]]:
        """

        Gets a summary of expenses for the group: Name + Total Paid.
        Since we joined participants to expenses, we need to do this carefully.
        Simulated aggregation in python for now as Supabase free tier might restrict complex views/joins.
        """
        # Get participants
        participants = await self.get_group_participants(group_id)
        if not participants:
            return []

        # Get expenses for these participants
        p_ids = [p['id'] for p in participants]
        expenses = self.supabase.table("expenses").select("*").in_("participant_id", p_ids).execute().data

        summary = {p['id']: {'name': p['name'], 'paid': 0.0} for p in participants}

        for exp in expenses:
            p_id = exp['participant_id']
            if p_id in summary:
                summary[p_id]['paid'] += float(exp['total_amount'])
        
        return list(summary.values())

