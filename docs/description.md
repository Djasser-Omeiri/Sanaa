# SANAA
## Microservices: Project Description

Local manual services marketplace

## 1. Context

SANAA is a web platform that connects people who need a skilled manual worker (such as a plumber, painter or electrician) with qualified professionals nearby. It is built around the client’s job request and the worker’s verifiable portfolio.

The GP project delivered the product as a Django application with a React front end. The WAMS project keeps the same product and public API while restructuring the backend into microservices. The project architecture uses four services: Auth, Workers, Jobs and Notifications.

## 2. Business needs

The GP specification identifies the main objective as helping clients find qualified workers by browsing verified posts by category or by publishing a job request so that workers of the matching trade can apply. Its secondary objectives are to save clients’ time, build trust through approved posts, ratings and worker scores, give skilled workers more visibility and new clients, and offer a simple, familiar experience.

The platform supports the following activities:

- **Discover workers:** clients browse and filter workers by category/trade and distance.
- **Publish a request:** clients provide the type of work, description, photos and location, selected automatically or manually.
- **Apply and choose:** workers matching the trade can apply; the client views applicants and confirms a worker.
- **Rate the work:** clients leave a rating and review after a job; worker scores are computed from client ratings.

## 3. Target users

| User | Role described in the GP specification |
|---|---|
| **Client** | Registers and logs in; searches for workers; publishes job requests; sees applicants and their profiles; confirms a worker; leaves a rating and review after a job. |
| **Worker** | Registers and logs in; creates a profile and portfolio; is searchable by trade and distance; views nearby requests matching the worker’s trade; applies to requests. |
| **Staff** | Reviews, approves or rejects workers’ posts before they are published. |

## 4. Functional requirements and constraints

The references below preserve the numbering and meaning of the GP Functional Specification Document.

| Ref. | Function |
|---|---|
| **FP1** | Allow users to register and log in securely. |
| **FP2** | Allow a client to post a job request (trade, description, photos) with location automatically or manually. |
| **FP3** | Allow workers to create a profile with a portfolio (pictures, descriptions and proof of past work). |
| **FP4** | Allow staff to review, approve or reject workers’ posts before they are published. |
| **FP5** | Allow clients to search and filter workers by trade and distance. |
| **FP6** | Allow workers to view nearby job requests matching their trade. |
| **FP7** | Allow workers to apply to a job request. |
| **FP8** | Allow a client to see the profiles of workers who applied to the client’s request and contact them by phone. |
| **FP9** | Allow a client to confirm in the web app the worker they agreed with, or contact another applicant if there is no agreement. |
| **FP10** | Allow clients to leave a rating and review after a job. |
| **FP11** | Compute a score for each worker from client ratings. |

**Constraint functions:**

- **FC1:** compatibility with common devices, including Android mobile browsers.
- **FC2:** protection of personal data and user location.
- **FC3:** interface language support in Arabic, French and English.

## 5. Technical constraints

The following constraints are stated in the WAMS architecture/task document and the GP technical specification.

| Area | Constraint / specified choice |
|---|---|
| **Backend** | Django and Django REST Framework; the GP application layers are kept. |
| **Frontend** | React application; it uses Traefik as its single entry point. |
| **Databases** | PostgreSQL; each microservice has its own database. Databases and models are not shared. |
| **Messaging** | RabbitMQ carries events. Jobs publishes through an outbox; Workers and Notifications consume events. |
| **Service registry** | Consul. Each service registers and exposes `GET /health`. |
| **Routing** | Traefik reads service routes from Consul. |
| **Authentication** | Auth signs JWTs with RS256; other services verify tokens using the public key. |
| **Internal calls** | An internal service token is used for service-to-service calls. |
| **Containerization** | Docker and Docker Compose. |
| **Deployment** | Five logical servers run across four team PCs. Infrastructure and Notifications share one PC. |

## 6. Justification of the domain

The GP specification describes a problem in which finding a reliable manual worker often depends on word of mouth, informal contacts or social media. Clients may have difficulty checking previous work, comparing professionals and finding someone nearby. Skilled workers may have limited visibility beyond their own contacts. SANAA addresses this stated problem with job requests, worker portfolios, staff approval, ratings and worker scores.

The project architecture separates the platform into the four services identified in the WAMS task document: Auth, Workers, Jobs and Notifications. This separation follows the service boundaries defined by the project rather than introducing additional service areas.

## 7. Why SANAA uses microservices

The WAMS architecture describes the following reasons and mechanisms:

- **Separate service responsibilities:** the application is divided into Auth, Workers, Jobs and Notifications, with each service owning its data.
- **Independent scaling:** Workers can run in two instances behind Traefik, as specified in the architecture task document.
- **Asynchronous events:** Jobs publishes job and review events through an outbox and RabbitMQ. Notifications consumes job and review events; Workers consumes `review.created` to update the worker score.
- **Immediate internal communication:** the Jobs service uses a direct internal HTTP call to Workers when it needs an immediate eligibility/trade answer for an application.
- **Authentication:** Auth signs JWTs with RS256. Other services verify them using the public key.

## 8. System architecture

The diagram below is the architecture image supplied for this document. It shows the React browser application, Traefik, the four services, their databases, RabbitMQ and Consul.

![SANAA microservices architecture](diagrams/Architecture_Diagram-2026-12-12-180916.png)

*Figure 1. SANAA microservices architecture diagram supplied for M0.4.*

## 9. Service responsibilities and ports

The service ownership, event behavior and ports below follow the WAMS architecture description.

| Service | Owns | Events | Port | Database |
|---|---|---|---:|---|
| **Auth** | Users, roles and language; signs the JWT. | No events specified. | 8001 | Auth database |
| **Workers** | Trades, worker profiles and portfolio posts. | Consumes `review.created` from `workers.q` to update the score. | 8002 | Workers database |
| **Jobs** | Job requests, photos, applications, reviews and outbox. | Publishes job and review events. | 8003 | Jobs database |
| **Notifications** | Notifications and IDs of events already processed. | Consumes job and review events. | 8004 | Notifications database |

## 10. Infrastructure ports

| Component | Port |
|---|---:|
| Traefik entry point | 80 |
| Traefik dashboard | 8081 |
| Consul | 8500 |
| RabbitMQ | 5672 |
| RabbitMQ management page | 15672 |
| React static app | 8080 |

## 11. Deployment layout

| Logical server | Runs | Database |
|---|---|---|
| **S1 — Infrastructure** | Traefik, Consul, RabbitMQ with management page, React app as static files | No database |
| **S2 — Auth** | Auth service | Auth database |
| **S3 — Workers** | Workers service | Workers database |
| **S4 — Jobs** | Jobs service, outbox loop, request photos | Jobs database |
| **S5 — Notifications** | Notifications service and its consumer | Notifications database |

The five logical servers run on four PCs. S1 (Infrastructure) and S5 (Notifications) share one PC. The infrastructure components are not microservices.

## 12. Request flow through the system

The following sequence is summarized from the WAMS architecture description:

1. A client registers and logs in through the React application. Traefik routes the call to Auth, which returns a signed JWT (RS256, valid for 30 minutes).
2. A worker creates a profile and portfolio posts in Workers. Staff approve the posts before they become public.
3. The client publishes a request in Jobs. Staff approve it and it becomes visible to nearby workers.
4. A worker applies. Jobs calls Workers through an internal HTTP request to check whether the worker practises the requested trade.
5. The client confirms a worker. Jobs saves the change and an outbox row in one transaction; the publisher then sends the event to RabbitMQ.
6. Notifications consumes the event and stores a notification. The client and worker can read it on the notifications screen.
7. After the job, the client completes it and leaves a review. The review event updates the worker score in Workers.

## 13. Scope boundaries from the GP specification

**Included:** user accounts (client, worker and staff); worker profiles, portfolios and posts; staff approval of workers’ posts; browsing and filtering workers by category; client job requests with description, category, photos and location; ratings and reviews; worker score; worker applications; and client confirmation of a chosen worker.

**Excluded:** online payment and legal contracts/invoicing; insurance management; real-time GPS tracking during the job; SMS or one-time-code phone verification; in-app chat or calls. The GP document also states that notifications are not part of the original GP scope; the WAMS architecture introduces the Notifications service.
