# SANAA manual test sheet (M2.5)

One sheet for every manual check of the whole story. Follow it row by row, in order, and fill
the last three columns: **Result** (`OK` or `FAIL` + one line on what you saw), **Date** and
**Tester**. Who uses it: the split checks (M3.6), the real servers (M6.4) and every rehearsal.

Copy the empty table into a new file (or a sheet) for each run; keep this one clean.

## Before you start

1. Start the system (the local stack of M2.3, from the project root):
   - `.env`: copy the new lines of `.env.example` into your `.env` (`RABBITMQ_USER`,
     `RABBITMQ_PASSWORD`, `RABBITMQ_URL`, `CONSUL_HOST`, `AUTH_DB_PASSWORD`,
     `WORKERS_DB_PASSWORD`, `JOBS_DB_PASSWORD`, `NOTIFICATIONS_DB_PASSWORD`) and replace every
     `change-me` with a real value. The password in `RABBITMQ_URL` must be the same as
     `RABBITMQ_PASSWORD`. If `docker compose up` stops with "set ... in .env", a line is missing.
   - `docker compose up --build -d`, then `docker compose ps`: wait until every line shows
     **(healthy)**.
   - The services create their own tables when they start. Fill the demo data, from the
     project root: `python scripts/seed_demo.py` (running it twice changes nothing).
   - Frontend: `cd frontend`, `npm install`, create `frontend/.env.local` with
     `VITE_API_URL=http://localhost/api/v1` (the API through Traefik, port 80) and
     `VITE_USE_MOCK_AUTH=false`, then `npm run dev` and open http://localhost:5173
   - On the real servers (M6.4), start the stack as the README says and run
     `python scripts/seed_demo.py --api http://<S1 address>/api/v1`; the API address stays the
     address of Traefik.
2. Use **two different browsers** (or one normal window and one private window), so two
   people can be logged in at the same time. Log out between roles in the same window.
3. Demo accounts from `scripts/seed_demo.py` (password of every account: `Demo-Pass-2026`):

   | Role | Phone | Name |
   |---|---|---|
   | staff | 0555100000 | Demo Staff |
   | worker | 0555100011 | Karim Mansouri (plumber, Algiers centre, radius 20 km) |

4. New accounts created by this sheet (password: `Test-Pass-2026`):

   | Role | Phone | Name |
   |---|---|---|
   | client | 0555200001 | Test Client |
   | worker | 0555200002 | Test Worker |

   If you run the sheet again on the same database, use new phone numbers (0555200003...)
   or reset the database first (`docker compose down -v`, then step 1 again).
5. Have **4 photos** ready on your computer (JPEG, PNG or WebP, less than 5 MB each).
6. In rows 9 and 22, put the pin near the centre of **Algiers**: both workers search there.

## The test sheet

| # | Who | Step | Expected result | Result | Date | Tester |
|---|---|---|---|---|---|---|
| **A** | | **Accounts** | | | | |
| 1 | client | Open the site, click **Sign up**. Choose **Client**, full name `Test Client`, phone `0555200001`, password `Test-Pass-2026`, click **Create Account**. | The account is created and you land on the client home ("Find workers and follow your requests"). | | | |
| 2 | client | Click **Log out**, then **Log in** with `0555200001` and `Test-Pass-2026`. | You are back on the client home. | | | |
| 3 | client | Log out. Log in with `0555200001` and a wrong password. | An error message, you stay on the login page. | | | |
| 4 | worker | Sign up as **Worker**: `Test Worker`, phone `0555200002`, password `Test-Pass-2026`. | You land on the worker dashboard. | | | |
| **B** | | **Worker profile and portfolio** | | | | |
| 5 | worker | Open **My Profile**, click **Create profile**. Choose the trade **Plumber**, write a short bio, set the base location near the centre of Algiers (map or **Use my current location**), radius **20 km**, save. | "Your profile was created." The profile shows Plumber, the base location and 20 km. | | | |
| 6 | worker | Click **Add post**. Title `Bathroom pipes`, a description, add **only 2 photos**, click **Submit for review**. | Refused: "Add at least 3 photos (2 added)". | | | |
| 7 | worker | Add a third photo, click **Submit for review**. | "Your post was sent to staff for review." The post shows **Waiting for staff review**. | | | |
| 8 | staff | Log in as staff (`0555100000`). Open **Pending Posts**, open `Bathroom pipes`, check the photos, click **Approve**. | "Post approved. It is now visible to clients." The post leaves the queue and appears in **Review History** as Approved. | | | |
| **C** | | **Client request and its moderation** | | | | |
| 9 | client | Log in as Test Client. **My Requests** → **Post a request**. Trade **Plumber**, description `Leaking pipe under the sink`, 1 photo, put the pin near the centre of Algiers, general area `Bab Ezzouar`, click **Send for review**. | "Your request was sent for review." In **My Requests** it shows **Waiting for approval**. | | | |
| 10 | staff | Open **Client Requests**, open the new request. Write the rejection reason `Please add the floor and the type of pipe`, click **Reject**. | "Request rejected. The client will see your reason." | | | |
| 11 | client | Open the request in **My Requests**. | It shows **Rejected** with the reason from row 10, and an **Edit and send again** button. | | | |
| 12 | client | Click **Edit and send again**, add `2nd floor, copper pipe` to the description, click **Save and send for review**. | "Your request was sent again for review." Status back to **Waiting for approval**. | | | |
| 13 | staff | Open **Client Requests**, open the request (the new description is shown), click **Approve**. | "Request approved. Workers of the trade nearby can now see it." | | | |
| **D** | | **Applications** | | | | |
| 14 | worker | Log in as Test Worker. Open **Nearby Requests**. | The request `Leaking pipe under the sink` is in the list with **Bab Ezzouar** as its area and a distance. | | | |
| 15 | worker | Click **View request**, then **Apply to this request**. | "Your application was sent to the client." | | | |
| 16 | worker | On the same request, look for the apply button again. | You cannot apply twice: the page shows **Your application** ("The client has not chosen a worker yet."). | | | |
| 17 | worker | Log in as Karim (`0555100011`, `Demo-Pass-2026`). **Nearby Requests**, open the same request, click **Apply to this request**. | "Your application was sent to the client." Karim is the second applicant. | | | |
| 18 | client | Log in as Test Client. Open the request in **My Requests**. | **2 applicants**: Test Worker and Karim, each with phone, trades, score (Karim: stars and reviews; Test Worker: "No reviews yet") and **Show portfolio**. Test Worker's portfolio shows `Bathroom pipes`. | | | |
| 19 | client | Click **Confirm this worker** under Test Worker, then **Yes, confirm**. | "Worker confirmed. You can now call them to arrange the job." The request shows **Worker confirmed** with Test Worker's name and phone. | | | |
| 20 | worker | Log in as Test Worker, open **My Applications**. Then log in as Karim and open **My Applications**. | Test Worker: **Confirmed**. Karim: **Not selected**. | | | |
| **E** | | **Job done and review** | | | | |
| 21 | client | Log in as Test Client, open the request, click **Mark job as completed**, then **Yes, it is completed**. | "The job is marked as completed." Status **Completed**, and a **Rate the worker** button appears. | | | |
| 22 | client | Click **Rate the worker**, choose **4 stars**, comment `Fast and clean work`, click **Send my review**. | "Thank you, your review was sent." The request shows "You reviewed this worker. Thank you!". | | | |
| 23 | client | Open the review form of the same request again (go back and click **Rate the worker** if shown, or type the address `/client/requests/<id>/review`). | "Already reviewed": a second review is refused. | | | |
| 24 | client | **Find Workers**: trade **Plumber**, pin near the centre of Algiers, **Search**. Open Test Worker's profile. | Test Worker's score is **4** with 4 stars **(1 review)**, and the review `Fast and clean work` is listed under **Ratings & reviews**. | | | |
| **F** | | **Privacy** | | | | |
| 25 | client | Post a second request (Plumber, pin near Algiers, area `Kouba`) and **do not** approve it yet. Then log in as Test Worker and open **Nearby Requests**. | The `Kouba` request is **not** in the list (it is waiting for approval). | | | |
| 26 | worker | Still as Test Worker, type the address of that waiting request: `/worker/nearby/<id>` (take the id from the client's address bar). | The request does not open (not found or an error page). A worker cannot open a request that is not approved. | | | |
| 27 | staff | Log in as staff, open the `Kouba` request in **Client Requests**. | Staff see the trade, description, photos and **general area only**: no exact position (no map pin), no phone number, no client name. | | | |
| 28 | worker | As Test Worker, open any request from **Nearby Requests**. | Only the general area is shown, never the exact position, the client's name or the client's phone. | | | |
| 29 | client | As Test Client, open a public worker profile from **Find Workers**. | No phone number on the public profile. Phones appear only in the applicants list of your own request (row 18). | | | |
| **G** | | **Languages** | | | | |
| 30 | anyone | Click **العربية** in the language switch. | All texts switch to Arabic and the page reads **right to left** (menu and text start on the right). | | | |
| 31 | anyone | Click **Français**. | All texts switch to French, left to right. | | | |
| 32 | anyone | Click **English**. | All texts switch back to English, left to right. | | | |
| **H** | | **Later: run these rows only once the task in the step column is merged** | | | | |
| 33 | worker | **After M3.7.** As Test Worker, open **My Profile**, delete the post `Bathroom pipes`. | The post disappears from your profile and from the public profile; its photos no longer open. | | | |
| 34 | client | **After M3.8.** As Test Client, delete the `Kouba` request (no applicant yet). | The request disappears from **My Requests**. | | | |
| 35 | client | **After M3.8.** Try to delete a request that has an applicant (post one, let a worker apply, then delete). | Refused: a request with an applicant cannot be deleted. It is still in **My Requests**. | | | |
| 36 | client | **After M4.4.** As Test Client, have a worker apply to an open request of yours, then open the notifications. | A new notification says a worker applied to your request. | | | |
| 37 | worker | **After M4.4.** As the confirmed worker, open the notifications after the client confirmed you, then after the review. | One notification for the confirmation and one for the review. | | | |
| 38 | client | **After M4.6.** Write a review (as in row 22), then open the worker's public profile. | The score changes a few seconds after the review (it now comes through RabbitMQ). | | | |

## How to report

- A `FAIL` row: write what you saw in **Result** and open an issue (or tell the owner of the
  task) with the row number.
- A row whose step or expected result is unclear: write `UNCLEAR` and why. The sheet is
  fixed before the merge; the count of unclear rows must be zero.
