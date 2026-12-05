
/**
 * Staff-facing delivery management component.
 *
 * This component provides:
 *     - Retrieval of order-specific deliveries.
 *     - Creation of deliveries for eligible orders.
 *     - Retrieval of eligible driver accounts.
 *     - Driver assignment and reassignment.
 *     - Delivery dispatch, completion, and cancellation.
 *     - Associated order status synchronization.
 *     - Historical delivery presentation.
 *     - Loading, refresh, and error states.
 *
 * This component is intended for administrators and
 * authorized restaurant owners.
 *
 * Frontend eligibility checks determine which controls
 * are displayed. Authorization, resource ownership, and
 * business-level validation remain the responsibility
 * of the backend.
 */


import {
    useCallback,
    useEffect,
    useId,
    useRef,
    useState,
} from "react";

import {
    assignDriver,
    createDelivery,
    getEligibleDrivers,
    getOrderDeliveries,
    updateDeliveryStatus,
} from "../../api/deliveries";

import {
    DELIVERY_STATUS,
    DELIVERY_ACTION_LABELS,
    canAssignDriver,
    canCreateDelivery,
    formatDeliveryTimestamp,
    getCurrentDelivery,
    getDeliveryStatusActions,
    getSynchronizedOrderStatus,
} from "../../utils/deliveryStatus";

import DeliveryStatusBadge from
    "../DeliveryStatusBadge/DeliveryStatusBadge";

import "./DeliveryManagement.css";


// ============================================================
// Driver Name Resolution
// ============================================================

/**
 * Resolve an assigned driver's display name.
 *
 * @param {string|null} driverId - Driver identifier.
 * @param {Array} drivers - Eligible driver summaries.
 * @returns {string} Readable driver information.
 *
 * Drivers may no longer appear in the eligible driver
 * collection if their accounts have become inactive
 * or otherwise ineligible since assignment.
 */
function getDriverName(driverId, drivers) {

    if (!driverId) {
        return "Not assigned";
    }

    const driver = drivers.find(
        (account) => account.id === driverId
    );

    return driver
        ? driver.name
        : `Driver ID: ${driverId}`;
}


// ============================================================
// Delivery Record Presentation
// ============================================================

/**
 * Display the stored details of a delivery record.
 *
 * @param {object} props - Component properties.
 * @param {object} props.delivery - Delivery record.
 * @param {Array} props.drivers - Eligible drivers.
 */
function DeliveryDetails({
    delivery,
    drivers,
}) {

    const createdAt = formatDeliveryTimestamp(
        delivery.created_at
    );

    const updatedAt = formatDeliveryTimestamp(
        delivery.updated_at
    );

    const deliveredAt = formatDeliveryTimestamp(
        delivery.delivered_at
    );

    return (
        <div className="delivery-management-details">

            <dl className="delivery-management-information">

                <div>
                    <dt>Delivery status</dt>

                    <dd>
                        <DeliveryStatusBadge
                            status={delivery.status}
                        />
                    </dd>
                </div>

                <div>
                    <dt>Delivery ID</dt>

                    <dd className="delivery-management-id">
                        {delivery.id}
                    </dd>
                </div>

                <div>
                    <dt>Assigned driver</dt>

                    <dd>
                        {getDriverName(
                            delivery.driver_id,
                            drivers
                        )}
                    </dd>
                </div>

                {createdAt && (
                    <div>
                        <dt>Created</dt>
                        <dd>{createdAt}</dd>
                    </div>
                )}

                {updatedAt && (
                    <div>
                        <dt>Last updated</dt>
                        <dd>{updatedAt}</dd>
                    </div>
                )}

                {deliveredAt && (
                    <div>
                        <dt>Delivered at</dt>
                        <dd>{deliveredAt}</dd>
                    </div>
                )}

            </dl>
        </div>
    );
}


// ============================================================
// Driver Assignment Controls
// ============================================================

/**
 * Display driver assignment and reassignment controls.
 *
 * The parent component manages driver retrieval and
 * persistent assignment operations.
 */
function DriverAssignmentControls({
    delivery,
    drivers,
    selectedDriver,
    onSelectDriver,
    onAssign,
    onRefreshDrivers,
    loadingDrivers,
    driverError,
    disabled,
}) {

    // Each order card requires a unique form control ID.
    const selectId = useId();

    const driverAlreadyAssigned = (
        Boolean(delivery.driver_id)
        && selectedDriver === delivery.driver_id
    );

    const selectedDriverEligible = drivers.some(
        (driver) => driver.id === selectedDriver
    );

    const assignmentDisabled = (
        disabled
        || loadingDrivers
        || Boolean(driverError)
        || !selectedDriver
        || !selectedDriverEligible
        || driverAlreadyAssigned
    );

    return (
        <div className="delivery-management-assignment">

            <div className="delivery-management-section-header">

                <h4>Driver Assignment</h4>

                <button
                    type="button"
                    className="delivery-management-secondary"
                    onClick={onRefreshDrivers}
                    disabled={disabled || loadingDrivers}
                >
                    Refresh drivers
                </button>

            </div>

            {loadingDrivers && (
                <p role="status">
                    Loading eligible drivers...
                </p>
            )}

            {driverError && (
                <p
                    role="alert"
                    className="delivery-management-error"
                >
                    Unable to retrieve drivers:{" "}
                    {driverError}
                </p>
            )}

            {!loadingDrivers
                && !driverError
                && drivers.length === 0 && (
                    <p className="delivery-management-notice">
                        No eligible drivers are currently
                        available for assignment.
                    </p>
                )}

            <label htmlFor={selectId}>
                Select driver
            </label>

            <div className="delivery-management-driver-controls">

                <select
                    id={selectId}
                    value={selectedDriver}
                    onChange={(event) =>
                        onSelectDriver(event.target.value)
                    }
                    disabled={
                        disabled
                        || loadingDrivers
                        || Boolean(driverError)
                        || drivers.length === 0
                    }
                >
                    <option value="">
                        Choose a driver
                    </option>

                    {drivers.map((driver) => (
                        <option
                            key={driver.id}
                            value={driver.id}
                        >
                            {driver.name}
                        </option>
                    ))}
                </select>

                <button
                    type="button"
                    className="delivery-management-primary"
                    onClick={onAssign}
                    disabled={assignmentDisabled}
                >
                    {delivery.driver_id
                        ? "Reassign driver"
                        : "Assign driver"}
                </button>

            </div>

            <p className="delivery-management-help">
                Drivers may receive multiple assignments,
                but can only dispatch one delivery at a time.
            </p>

        </div>
    );
}


// ============================================================
// Historical Delivery Records
// ============================================================

/**
 * Display previous delivery attempts without providing
 * controls for modifying historical records.
 */
function DeliveryManagementHistory({
    deliveries,
    drivers,
}) {

    if (deliveries.length === 0) {
        return null;
    }

    return (
        <details className="delivery-management-history">

            <summary>
                Previous deliveries ({deliveries.length})
            </summary>

            <ul>
                {deliveries.map((delivery) => (
                    <li key={delivery.id}>

                        <DeliveryDetails
                            delivery={delivery}
                            drivers={drivers}
                        />

                    </li>
                ))}
            </ul>

        </details>
    );
}


// ============================================================
// Delivery Management Component
// ============================================================

/**
 * Manage deliveries associated with an individual order.
 *
 * @param {object} props - Component properties.
 * @param {string} props.orderId - Associated order ID.
 * @param {string} props.orderStatus - Current order status.
 * @param {Function} props.onOrderStatusChange - Optional
 *     callback receiving the order ID and synchronized
 *     order status after successful delivery progression.
 */
function DeliveryManagement({
    orderId,
    orderStatus,
    onOrderStatusChange,
}) {

    // Associated delivery and driver information.
    const [deliveries, setDeliveries] = useState([]);
    const [drivers, setDrivers] = useState([]);
    const [selectedDriver, setSelectedDriver] = useState("");

    // Delivery retrieval state.
    const [loading, setLoading] = useState(true);
    const [refreshing, setRefreshing] = useState(false);
    const [retrievalError, setRetrievalError] = useState("");

    // Driver retrieval state.
    const [loadingDrivers, setLoadingDrivers] = useState(false);
    const [driverError, setDriverError] = useState("");

    // Persistent operation state.
    const [operation, setOperation] = useState(null);
    const [operationError, setOperationError] = useState("");
    const [successMessage, setSuccessMessage] = useState("");

    // Cancellation requires explicit confirmation.
    const [confirmCancellation, setConfirmCancellation] =
        useState(false);

    // Request identifiers prevent outdated retrieval
    // responses from overwriting more recent information.
    const deliveryRequestId = useRef(0);
    const driverRequestId = useRef(0);

    // The immediate operation lock prevents repeated
    // clicks before React renders disabled controls.
    const operationLock = useRef(false);

    // Track the current component lifecycle so responses
    // from obsolete operations are ignored.
    const generation = useRef(0);


    // ========================================================
    // Current Delivery and Available Actions
    // ========================================================

    const currentDelivery = getCurrentDelivery(
        deliveries
    );

    const previousDeliveries = deliveries.filter(
        (delivery) =>
            delivery.id !== currentDelivery?.id
    );

    const creationAllowed = canCreateDelivery(
        orderStatus,
        deliveries
    );

    const assignmentAllowed = canAssignDriver(
        currentDelivery,
        orderStatus
    );

    const statusActions = getDeliveryStatusActions(
        currentDelivery,
        orderStatus
    );

    // Disable management operations when the associated
    // delivery collection has not been retrieved reliably.
    const controlsDisabled = (
        loading
        || refreshing
        || operation !== null
        || Boolean(retrievalError)
    );


    // ========================================================
    // Associated Delivery Retrieval
    // ========================================================

    const loadDeliveries = useCallback(async () => {

        if (operationLock.current) {
            return;
        }

        const currentRequest = ++deliveryRequestId.current;

        setRefreshing(true);
        setRetrievalError("");

        try {

            const data = await getOrderDeliveries(
                orderId
            );

            if (
                currentRequest !== deliveryRequestId.current
            ) {
                return;
            }

            setDeliveries(data);

        } catch (err) {

            if (
                currentRequest === deliveryRequestId.current
            ) {
                setRetrievalError(err.message);
            }

        } finally {

            if (
                currentRequest === deliveryRequestId.current
            ) {
                setLoading(false);
                setRefreshing(false);
            }
        }

    }, [orderId]);


    // ========================================================
    // Eligible Driver Retrieval
    // ========================================================

    const loadDrivers = useCallback(async () => {

        const currentRequest = ++driverRequestId.current;

        setLoadingDrivers(true);
        setDriverError("");

        try {

            const data = await getEligibleDrivers();

            if (
                currentRequest !== driverRequestId.current
            ) {
                return;
            }

            setDrivers(data);

        } catch (err) {

            if (
                currentRequest === driverRequestId.current
            ) {
                setDriverError(err.message);
            }

        } finally {

            if (
                currentRequest === driverRequestId.current
            ) {
                setLoadingDrivers(false);
            }
        }

    }, []);


    // ========================================================
    // Component Initialization and Cleanup
    // ========================================================

    useEffect(() => {

        generation.current += 1;

        operationLock.current = false;

        setDeliveries([]);
        setDrivers([]);
        setSelectedDriver("");

        setLoading(true);
        setLoadingDrivers(false);

        setOperation(null);
        setOperationError("");
        setDriverError("");
        setSuccessMessage("");
        setConfirmCancellation(false);

        loadDeliveries();

        return () => {

            generation.current += 1;

            deliveryRequestId.current += 1;
            driverRequestId.current += 1;
        };

    }, [loadDeliveries]);


    // ========================================================
    // Driver Information Loading
    // ========================================================

    // Retrieve driver information only when a delivery
    // exists and driver details are relevant.
    const needsDrivers = Boolean(
        currentDelivery
        && (
            currentDelivery.driver_id
            || assignmentAllowed
        )
    );

    useEffect(() => {

        if (needsDrivers) {
            loadDrivers();
        }

        return () => {
            driverRequestId.current += 1;
        };

    }, [orderId, needsDrivers, loadDrivers]);


    // ========================================================
    // Driver Selection Synchronization
    // ========================================================

    const currentDeliveryId = currentDelivery?.id;

    const assignedDriverId = (
        currentDelivery?.driver_id ?? ""
    );

    useEffect(() => {

        // Default to the assigned driver when that
        // driver remains eligible for assignment.
        const assignedDriverEligible = drivers.some(
            (driver) => driver.id === assignedDriverId
        );

        setSelectedDriver(
            assignedDriverEligible
                ? assignedDriverId
                : ""
        );

    }, [
        currentDeliveryId,
        assignedDriverId,
        drivers,
    ]);


    // ========================================================
    // Successful Delivery Record Updates
    // ========================================================

    /**
     * Insert a newly created delivery or replace an
     * existing delivery with its updated backend record.
     */
    function applyDeliveryRecord(updatedDelivery) {

        setDeliveries((current) => {

            const exists = current.some(
                (delivery) =>
                    delivery.id === updatedDelivery.id
            );

            if (!exists) {
                return [
                    updatedDelivery,
                    ...current,
                ];
            }

            return current.map((delivery) =>
                delivery.id === updatedDelivery.id
                    ? updatedDelivery
                    : delivery
            );
        });
    }


    // ========================================================
    // Persistent Operation Execution
    // ========================================================

    /**
     * Execute a delivery modification request.
     *
     * @param {string} operationName - Operation identifier.
     * @param {Function} action - Backend request function.
     * @param {string} message - Success message.
     *
     * Persistent records are updated only after the
     * backend confirms that the operation succeeded.
     */
    async function executeOperation(
        operationName,
        action,
        message
    ) {

        if (
            operationLock.current
            || controlsDisabled
        ) {
            return;
        }

        operationLock.current = true;

        const currentGeneration = generation.current;

        setOperation(operationName);
        setOperationError("");
        setSuccessMessage("");
        setConfirmCancellation(false);

        // Invalidate any older retrieval response before
        // applying the result of a persistent modification.
        deliveryRequestId.current += 1;

        try {

            const updatedDelivery = await action();

            if (
                currentGeneration !== generation.current
            ) {
                return;
            }

            applyDeliveryRecord(updatedDelivery);

            // Only dispatch and completion synchronize
            // the associated order's status.
            if (operationName === "status") {

                const synchronizedStatus =
                    getSynchronizedOrderStatus(
                        updatedDelivery.status,
                        orderStatus
                    );

                if (
                    synchronizedStatus !== orderStatus
                    && onOrderStatusChange
                ) {

                    onOrderStatusChange(
                        orderId,
                        synchronizedStatus
                    );
                }
            }

            setSuccessMessage(message);

        } catch (err) {

            if (
                currentGeneration === generation.current
            ) {
                setOperationError(err.message);
            }

        } finally {

            if (
                currentGeneration === generation.current
            ) {

                operationLock.current = false;

                setOperation(null);
            }
        }
    }


    // ========================================================
    // Delivery Creation
    // ========================================================

    async function handleCreateDelivery() {

        if (!creationAllowed) {
            return;
        }

        await executeOperation(
            "create",
            () => createDelivery(orderId),
            "Delivery created successfully."
        );
    }


    // ========================================================
    // Driver Assignment and Reassignment
    // ========================================================

    async function handleAssignDriver() {

        if (
            !assignmentAllowed
            || !selectedDriver
            || selectedDriver === currentDelivery.driver_id
            || driverError
            || loadingDrivers
            || !drivers.some(
                (driver) => driver.id === selectedDriver
            )
        ) {
            return;
        }

        const message = currentDelivery.driver_id
            ? "Driver reassigned successfully."
            : "Driver assigned successfully.";

        await executeOperation(
            "assign",

            () => assignDriver(
                currentDelivery.id,
                selectedDriver
            ),

            message
        );
    }


    // ========================================================
    // Delivery Status Progression
    // ========================================================

    async function handleStatusUpdate(newStatus) {

        if (!statusActions.includes(newStatus)) {
            return;
        }

        const messages = {
            [DELIVERY_STATUS.OUT_FOR_DELIVERY]:
                "Delivery dispatched successfully.",

            [DELIVERY_STATUS.DELIVERED]:
                "Delivery completed successfully.",

            [DELIVERY_STATUS.CANCELLED]:
                "Delivery cancelled successfully.",
        };

        await executeOperation(
            "status",

            () => updateDeliveryStatus(
                currentDelivery.id,
                newStatus
            ),

            messages[newStatus]
        );
    }


    // ========================================================
    // Manual Delivery Refresh
    // ========================================================

    async function handleRefresh() {

        setOperationError("");
        setSuccessMessage("");
        setConfirmCancellation(false);

        await loadDeliveries();

        if (needsDrivers) {
            await loadDrivers();
        }
    }


    // ========================================================
    // Delivery Management Presentation
    // ========================================================

    return (
        <section
            className="delivery-management"
            aria-label="Delivery management"
            aria-busy={
                loading
                || refreshing
                || operation !== null
            }
        >

            <header className="delivery-management-header">

                <h3>Delivery Management</h3>

                <button
                    type="button"
                    className="delivery-management-secondary"
                    onClick={handleRefresh}
                    disabled={
                        loading
                        || refreshing
                        || operation !== null
                    }
                >
                    {refreshing
                        ? "Refreshing..."
                        : "Refresh delivery"}
                </button>

            </header>


            {/* Initial delivery retrieval */}
            {loading && (
                <p role="status">
                    Loading delivery information...
                </p>
            )}


            {/* Delivery retrieval errors */}
            {retrievalError && (
                <p
                    role="alert"
                    className="delivery-management-error"
                >
                    Unable to retrieve delivery information:{" "}
                    {retrievalError}
                </p>
            )}


            {/* Persistent operation errors */}
            {operationError && (
                <p
                    role="alert"
                    className="delivery-management-error"
                >
                    {operationError}
                </p>
            )}


            {/* Successful operations */}
            {successMessage && (
                <p
                    role="status"
                    className="delivery-management-success"
                >
                    {successMessage}
                </p>
            )}


            {/* Pending modification request */}
            {operation && (
                <p
                    role="status"
                    className="delivery-management-help"
                >
                    Updating delivery information...
                </p>
            )}


            {/* Orders without existing deliveries */}
            {!loading
                && !retrievalError
                && !currentDelivery && (
                    <p className="delivery-management-notice">
                        No delivery has been arranged
                        for this order.
                    </p>
                )}


            {/* Current delivery information */}
            {!loading && currentDelivery && (
                <>

                    {retrievalError && (
                        <p className="delivery-management-help">
                            Previously retrieved information is
                            displayed. Refresh delivery information
                            before making further changes.
                        </p>
                    )}

                    <DeliveryDetails
                        delivery={currentDelivery}
                        drivers={drivers}
                    />


                    {/* Driver assignment controls */}
                    {assignmentAllowed && (
                        <DriverAssignmentControls
                            delivery={currentDelivery}
                            drivers={drivers}
                            selectedDriver={selectedDriver}
                            onSelectDriver={setSelectedDriver}
                            onAssign={handleAssignDriver}
                            onRefreshDrivers={loadDrivers}
                            loadingDrivers={loadingDrivers}
                            driverError={driverError}
                            disabled={controlsDisabled}
                        />
                    )}


                    {/* Explain unavailable dispatch */}
                    {currentDelivery.status ===
                        DELIVERY_STATUS.ASSIGNED
                        && orderStatus !== "ready" && (
                            <p className="delivery-management-notice">
                                The order must be ready before
                                its delivery can be dispatched.
                            </p>
                        )}


                    {/* Delivery lifecycle controls */}
                    {statusActions.length > 0 && (
                        <div className="delivery-management-actions">

                            {statusActions.map((nextStatus) => {

                                const cancellation = (
                                    nextStatus ===
                                    DELIVERY_STATUS.CANCELLED
                                );

                                return (
                                    <button
                                        key={nextStatus}
                                        type="button"
                                        className={
                                            cancellation
                                                ? "delivery-management-danger"
                                                : "delivery-management-primary"
                                        }
                                        disabled={
                                            controlsDisabled
                                            || confirmCancellation
                                        }
                                        onClick={() => {

                                            if (cancellation) {
                                                setConfirmCancellation(
                                                    true
                                                );

                                                return;
                                            }

                                            handleStatusUpdate(
                                                nextStatus
                                            );
                                        }}
                                    >
                                        {
                                            DELIVERY_ACTION_LABELS[
                                                nextStatus
                                            ]
                                        }
                                    </button>
                                );
                            })}

                        </div>
                    )}


                    {/* Cancellation confirmation */}
                    {confirmCancellation
                        && statusActions.includes(
                            DELIVERY_STATUS.CANCELLED
                        ) && (
                            <div
                                className="delivery-management-confirmation"
                                role="group"
                                aria-label="Confirm delivery cancellation"
                            >

                                <p>
                                    Cancel this delivery?
                                    The associated order will
                                    not be cancelled.
                                </p>

                                <div
                                    className="delivery-management-actions"
                                >

                                    <button
                                        type="button"
                                        className="delivery-management-danger"
                                        disabled={controlsDisabled}
                                        onClick={() =>
                                            handleStatusUpdate(
                                                DELIVERY_STATUS.CANCELLED
                                            )
                                        }
                                    >
                                        Confirm cancellation
                                    </button>

                                    <button
                                        type="button"
                                        className="delivery-management-secondary"
                                        onClick={() =>
                                            setConfirmCancellation(
                                                false
                                            )
                                        }
                                    >
                                        Keep delivery
                                    </button>

                                </div>

                            </div>
                        )}

                </>
            )}


            {/* Delivery creation and replacement */}
            {!loading
                && !retrievalError
                && creationAllowed && (
                    <div className="delivery-management-actions">

                        <button
                            type="button"
                            className="delivery-management-primary"
                            disabled={controlsDisabled}
                            onClick={handleCreateDelivery}
                        >
                            {currentDelivery
                                ? "Create replacement delivery"
                                : "Create delivery"}
                        </button>

                    </div>
                )}


            {/* Explain unavailable delivery creation */}
            {!loading
                && !retrievalError
                && !currentDelivery
                && !creationAllowed && (
                    <p className="delivery-management-help">
                        A delivery can be created once the
                        order is confirmed, being prepared,
                        or ready.
                    </p>
                )}


            {/* Historical delivery information */}
            {!loading && (
                <DeliveryManagementHistory
                    deliveries={previousDeliveries}
                    drivers={drivers}
                />
            )}

        </section>
    );
}


export default DeliveryManagement;
