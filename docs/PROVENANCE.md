# Generative AI Use and Provenance

This is the team's shared record of AI contributions to project artifacts. Add an entry when AI output affects work that becomes part of the project.

## Entry 1 — User story issue template

- Student(s): Kiran Grewal
- Artifact: `.github/ISSUE_TEMPLATE/user_story.md`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Draft a consistent template for user story issues.
- Influence: Used and adapted the generated template.
- Validation: Compared the template's user story statement and acceptance criteria sections with the lecture slides.
- PR or commit: PR #6

## Entry 2 — Backend CI workflow

- Student(s): Kiran Grewal
- Artifact: `.github/workflows/backend-tests.yml`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Set up automated backend tests for pull requests to `main`.
- Influence: Used and adapted the generated GitHub Actions workflow.
- Validation: GitHub Actions ran `python -m pytest` on PR #8; 7 tests passed.
- PR or commit: PR #8

## Entry 3 — Menu browsing backend (B1.2-B1.5)

- Student(s): Aleem Shaik
- Artifact: `backend/data/menu_items.json` (seed data), `backend/app/repositories/menu_repository.py` (`load_menu_items_by_restaurant`), `backend/app/services/menu_service.py` (`get_menu_for_restaurant`), `backend/app/api/routes/menu.py` (`GET /restaurants/{restaurant_id}/menu`), `backend/tests/test_menu_browse.py`
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the seed menu data, the browse-menu endpoint (repository, service and route layers) and its tests.
- Influence: Helped with code generation. I chose the tasks and the layered structure to match the team's existing code, reviewed each layer with the AI explaining it line by line.
- Validation: Ran `python3 -m pytest` locally (87 passed at that point); GitHub Actions passed on the PR.
- PR or commit: PR #93

## Entry 4 — Menu item details backend (B2.1-B2.3)

- Student(s): Aleem Shaik
- Artifact: `backend/app/repositories/menu_repository.py` (`load_menu_item_by_id`), `backend/app/services/menu_service.py` (`get_menu_item_for_restaurant`), `backend/app/api/routes/menu.py` (`GET /restaurants/{restaurant_id}/menu/{item_id}`), `backend/tests/test_menu_item_details.py`
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the endpoint that returns one menu item, with 404 handling for a missing restaurant or item, and its tests.
- Influence: Helped with code generation and testing. I reviewed each layer with the AI explaining it line by line to understand thoroughly how everything works.
- Validation: Ran `python3 -m pytest` locally (98 passed); GitHub Actions passed on the PR.
- PR or commit: PR #96

## Entry 5 — Menu browsing and menu item details frontend (B1.6-B1.8, B2.4-B2.5)

- Student(s): Aleem Shaik
- Artifact: `frontend/src/api/menu.js` (`getMenu`, `getMenuItem`), `frontend/src/components/MenuList/`, `frontend/src/pages/MenuItemDetails/`, route added in `frontend/src/App.jsx`, `frontend/src/pages/RestaurantDetails/RestaurantDetails.jsx` (placeholder replaced by `MenuList`), `frontend/src/tests/MenuList.test.jsx`, `frontend/src/tests/MenuItemDetails.test.jsx`
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the menu list and menu item details UI (loading, error and empty states) and the frontend tests for them.
- Influence: Helped with code generation, following the structure and style of the team's existing frontend. I reviewed the result, ran the app and tests which the AI helped with.
- Validation: `npx vitest run` passes all 13 new tests (the 2 failures in `App.test.jsx` are pre-existing and unrelated); manually checked in the browser: restaurant page, menu list, item details, back link.
- PR or commit: PR #100

## Entry 6 — Backend organization and documentation

- Student(s): Trinity Bell
- Artifact: backend/tests/ (reorganized into repository/, routes/, service/, and schemas_identifiers/), backend/app/core, backend/app/schemas/, backend/app/repositories/, backend/app/services/, backend/app/api/routes/, backend/app/main.py
- Label: AI-GENERATED
- AI Tool: ChatGPT
- Purpose: Reorganize and consolidate backend tests into route, service, and repository; standardize formatting; add comments to make the repository easier to understand.
- Influence: Quickly reorganize code into a standardized formatting and add comments. I manually reviewed each edit and added them myself in VS Code. 
- Validation: Ran python -m pytest locally after every change to verify no functionality was lost. 
- PR or commit: 

## Entry 7 — Authentication stub (E2.13)

- Student(s): Aleem Shaik
- Artifact: `backend/app/api/dependencies.py` (`get_current_user`, `require_role`), `backend/tests/routes/test_auth_dependencies.py`
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate a temporary `get_current_user` dependency (returns a fixed fake customer) and a `require_role` dependency, so teammates can build cart, checkout and order routes before real authentication exists, plus tests for both.
- Influence: Helped with code generation. I created the issue and branch, chose the contract the team shares (`{id, role, active}`) and ran the tests; the AI explained how FastAPI dependencies work.
- Validation: Ran `python -m pytest` locally (135 passed); GitHub Actions to confirm on the pull request.
- PR or commit: Closes issue #147

## Entry 8 — Shopping cart backend tests

- Student(s): Kiran Grewal
- Artifact: test_cart_routes, test_cart_service
- Label: AI-GENERATED
- AI tool: OpenAI Codex
- Purpose: Aided with the the tests for the route and service layer
- Influence: Codex tested the cart changes using the team's JSON storage and shared identity dependency.
- Validation: Ran the backend pytest suite. Test counts are recorded in the pull request.

## Entry 9 — Shopping cart backend

- Student(s): Kiran Grewal
- Artifact: services/cart_service.py, api/routes/cart.py
- Label: AI-ASSISTED
- AI tool: OpenAI Codex
- Purpose: Assisted with the service and route layer, providing ideas and explanations.
- Influence: Service logic, FAST API endpoints
- Validation: Ran the backend pytest suite. Test counts are recorded in the pull request.

## Entry 10 — Customer accounts and authentication backend (E1.1-E1.13, E2.1-E2.9)

- Student(s): Aleem Shaik
- Artifact: `backend/app/core/security.py`, `backend/app/core/roles.py`, `backend/app/core/config.py`, `backend/app/core/identifiers.py` (`generate_customer_id`), `backend/app/schemas/customer.py`, `backend/app/schemas/auth.py`, `backend/app/repositories/customer_repository.py`, `backend/app/services/customer_service.py`, `backend/app/services/auth_service.py`, `backend/app/api/routes/customers.py`, `backend/app/api/routes/auth.py`, `backend/app/api/dependencies.py` (real `get_current_user`), `backend/app/api/routes/restaurants.py` (owner from the token), `backend/data/customers.json` (demo accounts), `backend/requirements.txt` (`bcrypt`, `PyJWT`), and the new tests under `backend/tests/`
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate customer registration, retrieval, update and deactivation, bcrypt password hashing, JWT login, the real `get_current_user`, role and ownership checks, and replacing the hard-coded `development_owner` in the restaurant routes, plus tests for all of it.
- Influence: Helped with code generation, following the structure and style of the team's existing route / service / repository layers. I chose the plan (JWT with bcrypt, the endpoint paths, 401 versus 403, deactivation keeps the record), reviewed each layer with the AI explaining it, and ran the tests.
- Validation: `python -m pytest` passes locally (229 passed). Logged in as the demo owner and admin accounts against the real data file. GitHub Actions to confirm on the pull request.
- PR or commit: Closes issues #145, #146 and their tasks E1.1-E1.13 and E2.1-E2.9

## Entry 11 — Order history retrieval and ownership

- Student(s): Gillpreet Singh
- Artifact: `backend/app/repositories/order_repository.py`, `backend/app/services/order_service.py`, `backend/app/api/routes/orders.py`, `backend/tests/routes/test_order_authorization.py`
- Label: AI-ASSISTED
- AI tool: Copilot
- Purpose: Implement order retrieval by ID and by customer, enforce customer ownership on both endpoints, and add tests for unauthorized access.
- Influence: Helped review the ownership checks and test structure. The repository and service functions already existed; the main additions were the 403 checks in the routes and the authorization tests.
- Validation: `python -m pytest tests/routes/test_order_authorization.py` passes. Full backend suite also passes.

## Entry 12 — Checkout order creation

- Student(s): Gillpreet Singh
- Artifact: `backend/app/services/checkout_service.py` (`checkout`), `backend/app/api/routes/checkout.py`, `backend/tests/service/test_checkout_service.py`
- Label: AI-ASSISTED
- AI tool: Copilot
- Purpose: Implement the checkout service that creates an order from a validated cart, persists it, clears the cart only after success, adds the POST /customers/{customer_id}/checkout endpoint, and writes the service tests.
- Influence: Helped with the checkout function structure, cart-clearing logic, route error handling, and test setup (including the temporary CartRepository monkeypatch). I reviewed the code, adjusted the repository handling so tests use the temp file, and ran the tests.
- Validation: Full backend suite also passes

## Entry 13 — Order status viewing (US K1: K1.1-K1.8)

- Student(s): Aleem Shaik
- Artifact: `backend/app/core/order_status.py`, `backend/app/schemas/order.py` (status validation, `OrderStatusResponse`), `backend/app/services/order_service.py` (`get_order_status`, default status), `backend/app/api/routes/orders.py` (`GET /orders/{order_id}/status`), `frontend/src/utils/orderStatus.js`, `frontend/src/components/OrderStatusBadge/`, `frontend/src/api/orders.js` (`getOrderStatus`), `frontend/src/pages/OrderHistory/OrderHistory.jsx`, `frontend/src/pages/OrderConfirmation/OrderConfirmation.jsx`, and the new backend and frontend tests
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the shared list of order statuses, status validation on the order schema, the status endpoint with owner-only access, the status display and refresh on the order pages, and tests for all of it.
- Influence: Helped with code generation, following the structure and style of the team's existing route / service / repository layers and test fixtures. I chose the task breakdown (K1.1-K1.8), agreed the plan for each layer before it was written (one shared status list, ownership checked in the route like the other order routes, orders saved without a status read as placed), and ran the tests.
- Validation: `python -m pytest` passes locally (402 passed) and `npx vitest run` passes locally (115 passed); the frontend builds with `vite build`. GitHub Actions to confirm on the pull request.
- PR or commit: Closes issues #255 and its tasks #256-#263 (K1.1-K1.8)

## Entry 14 - Backend Refactoring

- Student: Trinity
- Artifact: backend/(everything)
- Label: AI-GENERATED
- AI Tool: OpenAI
- Purpose: Add comments to the existing backend content. 
- Influence: Made the repository more readable for group members.
- Validation: Reran test suite after each section of the refactor.
- PR or commit: #226


## Entry 15 — Delivery creation and driver assignment (Epic L)

- Student: Trinity Bell
- Artifact:
  - `backend/app/core/exceptions.py`
  - `backend/app/core/roles.py`
  - `backend/app/schemas/delivery.py`
  - `backend/app/repositories/delivery_repository.py`
  - `backend/app/services/delivery_service.py`
  - `backend/app/api/routes/deliveries.py`
  - `backend/app/main.py`
  - `backend/scripts/__init__.py`
  - `backend/scripts/create_driver.py`
  - `backend/tests/conftest.py`
  - `backend/tests/app/test_delivery_repository.py`
  - `backend/tests/app/test_delivery_service.py`
  - `backend/tests/app/test_deliveries_routes.py`
  - `backend/tests/app/test_driver_provisioning.py`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Implement delivery creation, order eligibility
  validation, duplicate active delivery prevention, staff
  authorization, driver assignment, eligible driver discovery,
  and local driver account provisioning.
- Influence: Generated implementation and automated testing
  code following existing application architecture,
  documentation conventions, and testing practices.
- Validation: All existing and new tests passed.
- PR or commit: `feature/delivery-creation`


## Entry 16 — Delivery retrieval and ownership (Epic L)

- Student(s): Trinity Bell
- Artifact:
  - `backend/app/services/delivery_service.py`
  - `backend/app/api/routes/deliveries.py`
  - `backend/app/api/routes/orders.py`
  - `backend/tests/conftest.py`
  - `backend/tests/service/test_delivery_service.py`
  - `backend/tests/routes/test_deliveries_routes.py`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Implement individual and order-specific delivery
  retrieval, including customer ownership validation,
  restaurant ownership validation, administrator access,
  historical delivery retrieval, and chronological ordering.
- Influence: Generated service functions, authorization logic,
  API endpoints, shared testing fixtures, and automated tests
  following existing repository architecture and conventions.
- Validation: All past and new tests passed.
- PR or commit: `feature/delivery-retrieval`


## Entry 17 — Delivery status progression and persistence (Epic L)

- Student: Trinity Bell
- Artifact:
  - `backend/app/core/persistence.py`
  - `backend/app/repositories/order_repository.py`
  - `backend/app/repositories/delivery_repository.py`
  - `backend/app/services/delivery_service.py`
  - `backend/app/api/routes/deliveries.py`
  - `backend/tests/conftest.py`
  - `backend/tests/core/test_persistence.py`
  - `backend/tests/repository/test_order_repository.py`
  - `backend/tests/repository/test_delivery_repository.py`
  - `backend/tests/service/test_delivery_service.py`
  - `backend/tests/routes/test_deliveries_routes.py`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Implement delivery lifecycle progression,
  dispatch validation, delivery completion, cancellation,
  associated order synchronization, and coordinated JSON
  persistence.
- Influence: Generated shared persistence utilities,
  repository updates, service validation and progression
  functions, API endpoint definitions, testing fixtures,
  and automated tests following the existing repository
  architecture and documentation conventions.
- Validation: Full backend regression suite executed
  successfully. All tests passed, including persistence
  failure recovery, concurrent dispatch, authorization,
  order synchronization, and complete delivery lifecycle
  integration tests.
- PR or commit: `feature/delivery-retrieval`
## Entry 15 — Staff order status updates (US K2: K2.1-K2.10)

- Student(s): Aleem Shaik
- Artifact: `backend/app/core/order_status.py` (transition rules), `backend/app/repositories/order_repository.py` (`update_order_status`, `load_orders_by_restaurant`), `backend/app/services/order_service.py` (`update_order_status`, `staff_can_manage_order`, `get_orders_by_restaurant`, `can_view_restaurant_orders`), `backend/app/schemas/order.py` (`OrderStatusUpdate`), `backend/app/api/routes/orders.py` (`PATCH /orders/{order_id}/status`, `GET /restaurants/{restaurant_id}/orders`), `frontend/src/api/orders.js`, `frontend/src/utils/orderStatus.js`, `frontend/src/pages/OwnerOrders/`, `frontend/src/App.jsx`, `frontend/src/pages/OwnerDashboard/OwnerDashboard.jsx`, and the new backend and frontend tests
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the allowed order status transitions, the status update service and endpoint, owner and admin authorization, the restaurant orders endpoint, the owner order management page, and tests for all of it.
- Influence: Helped with code generation, following the structure and style of the team's existing route / service / repository layers and test fixtures. I chose the task breakdown (K2.1-K2.10), agreed the rules before they were written (one step at a time, placed and confirmed orders can be cancelled, delivered and cancelled are final, only the owner of the order's restaurant or an admin may update an order, invalid steps return 409), and ran the tests.
- Validation: `python -m pytest` passes locally (698 passed) and `npx vitest run` passes locally (142 passed). GitHub Actions to confirm on the pull request.
- PR or commit: Closes the K2 story and its tasks K2.1-K2.10

## Entry 16 — Customer order cancellation (US K3: K3.1-K3.9)

- Student(s): Aleem Shaik
- Artifact: `backend/app/core/order_status.py` (`CANCELLABLE_STATUSES`, `can_cancel`), `backend/app/services/order_service.py` (`cancel_order`, `customer_owns_order`, `OrderNotCancellableError`), `backend/app/api/routes/orders.py` (`POST /orders/{order_id}/cancel`), `frontend/src/api/orders.js` (`cancelOrder`), `frontend/src/utils/orderStatus.js` (`canCancelOrder`), `frontend/src/pages/OrderHistory/`, and the new backend and frontend tests
- Label: AI-GENERATED
- AI tool: Claude
- Purpose: Generate the cancellation eligibility rule, the cancel service and ownership check, the customer cancel endpoint, the Cancel Order button and its API call on the My Orders page, and tests for all of it.
- Influence: Helped with code generation, reusing the status rules from K2 so cancellation cannot disagree with them, and following the structure and style of the team's existing route / service / repository layers and test fixtures. I chose the task breakdown (K3.1-K3.9), agreed the rules before they were written (only placed and confirmed orders can be cancelled, only the customer who placed the order may cancel it, cancelled orders stay in order history, ineligible orders return 409), and ran the tests.
- Validation: `python -m pytest` passes locally (908 passed) and `npx vitest run` passes locally (175 passed). GitHub Actions to confirm on the pull request.
- PR or commit: Closes the K3 story and its tasks K3.1-K3.9

## Entry 17 — Business reporting backend (Epic 11)

- Student(s): Kiran Grewal
- Artifact: `backend/app/services/report_service.py`, `backend/tests/service/test_report_service.py`, `backend/tests/routes/test_report_routes.py`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Assist with the implementation of automated backend tests for revenue reports, item popularity reports, and order statistics.
- Influence: AI assisted with task breakdown, implementation guidance, code explanations, and test generation. 
- Validation: Ran the backend pytest suite locally (369 tests passed, including 23 reporting tests). Manually verified the three reporting endpoints through Swagger using an administrator account.
- PR or commit: Closes tasks M1.1-M1.7, M2.1-M2.4, and M3.1-M3.5.

## Entry 18 — Business reporting frontend (Epic 11)

- Student(s): Kiran Grewal
- Artifact: `frontend/src/api/reports.js`, `frontend/src/pages/AdminDashboard/`, `frontend/src/App.jsx`, `frontend/src/tests/AdminDashboard.test.jsx`
- Label: AI-GENERATED
- AI tool: ChatGPT
- Purpose: Generate the reporting administrator dashboard, dashboard styling, route integration, and automated frontend tests.
- Influence: AI generated code and provided implementation guidance and explanations, following the team's existing React frontend and authentication structure.
- Validation: Ran `npx vitest run src/tests/AdminDashboard.test.jsx` locally (5 tests passed). Ran the full frontend test suite using `npx vitest run` (180 tests passed across 24 test files).
- PR or commit: Closes tasks M1.8-M1.10, M2.5-M2.7, and M3.6-M3.8.