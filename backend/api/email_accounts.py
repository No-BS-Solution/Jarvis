"""JARVIS — Email accounts API (user-managed IMAP mailboxes)."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from tools import email_accounts as store

log = logging.getLogger("jarvis.api.email")
router = APIRouter(tags=["email"])


class EmailAccountCreate(BaseModel):
    label: str = ""
    host: str = "imap.gmail.com"
    username: str
    password: str = ""
    active: bool = True


class EmailAccountPatch(BaseModel):
    active: bool


@router.get("/email/accounts")
async def list_email_accounts():
    return {"accounts": store.list_accounts_public()}


@router.post("/email/accounts")
async def add_email_account(body: EmailAccountCreate):
    if not body.username.strip():
        raise HTTPException(400, "Email address is required.")
    return {"account": store.add_account(body.label, body.host, body.username,
                                         body.password, body.active)}


@router.patch("/email/accounts/{account_id}")
async def patch_email_account(account_id: str, body: EmailAccountPatch):
    if not store.set_active(account_id, body.active):
        raise HTTPException(404, "Account not found")
    return {"ok": True}


@router.delete("/email/accounts/{account_id}")
async def delete_email_account(account_id: str):
    if not store.delete_account(account_id):
        raise HTTPException(404, "Account not found")
    return {"ok": True}


@router.post("/email/accounts/test")
async def test_email_account(body: EmailAccountCreate):
    return await asyncio.to_thread(store.test_account, body.host, body.username, body.password)
