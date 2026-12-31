# Invoices by email

Suppliers send invoices to a mailbox, and the app checks it every 5 minutes. PDFs and photos attached to an email become invoices that wait under "חשבוניות", like uploaded ones. Nothing changes in stock or costs until you confirm.

## Set it up

1. **Open a new Gmail account only for invoices.** The app password below opens the whole mailbox, so don't use your main one.
2. **Turn on 2-Step Verification** in the new account: Google Account → Security.
3. **Create an app password** at <https://myaccount.google.com/apppasswords>. Google shows its 16 letters once.
4. **Put both in `.env`**, on the server or on your computer. Don't send the password to anyone:

   ```
   INVOICE_EMAIL=the-new-address@gmail.com
   INVOICE_EMAIL_PASSWORD="abcd efgh ijkl mnop"
   ```

5. **Restart:** `docker compose up -d` on a computer, or `docker compose -f docker-compose.prod.yml up -d` on the server.

The invoices screen then shows the address and when it was last checked. Send a test email with a PDF, then give the address to suppliers or forward their emails to it.

Another provider works if it allows IMAP on port 993 with a password: set `INVOICE_IMAP_HOST`.

## Good to know

- The first check goes back 30 days.
- **The mailbox is only read.** Emails are never deleted, moved or marked as read.
- **Links are not opened.** Some suppliers send a link instead of a file. Those emails, and files that can't be read, are listed under "מיילים לטיפול".
- Small pictures such as logos are ignored, and so is a file the app already has.
- **Anyone who knows the address can send to it**, and a sender's name can be faked. Check the invoice before confirming.
- Emails in the spam folder are not seen. Look there if an invoice is missing.
- The AI doesn't read emailed invoices by itself: open one and tap "קריאת החשבונית".
- One mailbox serves one restaurant.
- After changing the Google password, create a new app password.

What it is doing: `docker compose logs --tail 50 mailbox`
