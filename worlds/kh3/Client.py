"""Archipelago adapter, compatibility facade, and entrypoint for the KH3 client."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import Utils
from CommonClient import (
    ClientCommandProcessor,
    CommonContext,
    gui_enabled,
    logger,
    server_loop,
)
from NetUtils import ClientStatus

from .Bridge import (
    BRIDGE_PROTOCOL_NAME,
    BRIDGE_PROTOCOL_VERSION,
    KH3_WORLD_VERSION,
    BridgeProtocolError,
    validate_protocol_payload,
    validate_slot_data_payload,
)
from .bridge_support.files import (
    atomic_write_json,
    file_signature,
    load_optional_json_file,
    load_optional_json_file_once,
    load_optional_json_view,
    safe_unlink,
)
from .bridge_support.paths import RUNTIME_CURRENT_SAVE_SLOT_FILE
from .bridge_support.runtime_snapshots import NATIVE_RUNTIME_SNAPSHOT_SCHEMAS, bound_runtime_snapshot
from .BridgeSession import KH3BridgeSession
from .client_support import bridge_sync_service as bridge_sync_support
from .client_support import client_command_service as client_command_support
from .client_support import client_transport_service as client_transport_support
from .client_support import deathlink_service as deathlink_support
from .client_support import deathlink_settings
from .client_support import item_sync_service as item_sync_support
from .client_support import launch_preparation as launch_preparation_support
from .client_support import save_service as save_service_support
from .client_support import seed_guard as seed_guard_support
from .client_support import seed_policy_service as seed_policy_support
from .client_support import steam_cloud_client as steam_cloud_support
from .client_support.bridge_publication import BridgePublicationService, BridgeRefreshCallbacks, BridgeRefreshInput
from .client_support.bridge_publisher import OrderedBridgePublisher
from .client_support.bridge_runtime import (
    BridgePollCallbacks,
    BridgeWorkerOptions,
    run_integrated_bridge_worker,
    watch_bridge,
)
from .client_support.bridge_status_payload import BridgeStatusInput, build_bridge_status_payload
from .client_support.cli import parse_launch_arguments
from .client_support.client_packets import (
    ClientPacketCallbacks,
    ClientPacketService,
    ConnectedSetupCallbacks,
    ConnectedSetupService,
)
from .client_support.client_paths import ClientPaths, resolve_client_paths, resolve_game_root_paths
from .client_support.command_executor import (
    ClientCommandExecutor,
    CommandExecutionCallbacks,
)
from .client_support.connected_run import (
    AutoActivationCallbacks,
    AutoActivationRequest,
    ConnectedRunCallbacks,
    ConnectedRunService,
    SuspensionCallbacks,
)
from .client_support.connected_seed import ConnectedSeedRequest, ConnectedSeedService
from .client_support.connection_flow import ConnectionFlowCallbacks, ConnectionFlowService, ConnectionState
from .client_support.debug_bundle import export_kh3_debug_bundle
from .client_support.goa_download import (
    KH3_GOA_MOD_PATTERN,
    goa_mod_install_status,
    goa_mod_status_cache_path,
)
from .client_support.json_snapshot import freeze_slot_location_catalog
from .client_support.lifecycle_service import BridgeLifecycleService, LifecycleState, SaveDirectoryRestartCallbacks
from .client_support.mom_client import MoMClientRoute, MoMClientService
from .client_support.notification_service import ClientNotificationService, NotificationState
from .client_support.offline_bridge_service import (
    InstalledPakDiscoveryInput,
    OfflineBridgeInitializationInput,
    OfflineBridgeInitializationResult,
    OfflineBridgeService,
)
from .client_support.offline_startup import OfflineStartupCallbacks, OfflineStartupService
from .client_support.olympus_coliseum_compat import OlympusColiseumCompatResult
from .client_support.platform_seed_download import (
    KH3PlatformSeedDownloadService,
    kh3_platform_room_fallback_url,
    kh3_room_page_url_from_slot_data,
    kh3_slot_data_with_connected_room_url,
    normalize_kh3_room_page_url,
    open_kh3_room_page_url,
)
from .client_support.poptracker import PopTrackerSyncService, TrackerCallbacks, TrackerRoute
from .client_support.presentation import ClientStatusPresenter
from .client_support.recovery_commands import RecoveryCommandService
from .client_support.run_actions import ActiveRunSaves, RunActionCallbacks, RunActionService, RunSelection
from .client_support.run_connection import RunConnectionCallbacks, RunConnectionService, normalize_server_address
from .client_support.run_manager import (
    KH3RunActivationResult,
    KH3RunConnectionProfile,
    KH3RunDeleteResult,
    KH3RunInfo,
    KH3RunManagerError,
    KH3RunManagerService,
    KH3RunSuspensionResult,
    kh3_run_connection_affinity,
)
from .client_support.run_pruning import RunPruneCallbacks, RunPruningService
from .client_support.runtime_artifact_executor import RuntimeArtifactCallbacks, RuntimeArtifactExecutor
from .client_support.runtime_artifact_service import (
    ArtifactStatusInput,
    RuntimeArtifactPlan,
    RuntimeArtifactService,
)
from .client_support.secret_report_hint_service import SecretReportHintCallbacks, SecretReportHintService
from .client_support.seed_import_service import (
    KH3SeedImportResult,
    KH3SeedImportService,
    KH3SeedPreparationResult,
)
from .client_support.seed_paks import (
    KH3_AP_SEED_PAK_PATTERN,
    deactivate_incompatible_seed_paks,
    infer_kh3_ap_slot_name_from_pak_name,
    load_installed_kh3_ap_seed_metadata,
    seed_pak_metadata_cache_path,
)
from .client_support.seed_preparation import SeedPreparationCallbacks, SeedPreparationService
from .client_support.status_snapshot_service import ClientStatusSnapshotService
from .Data import (
    resolve_item_display_name,
)
from .ExternalBridge import (
    KH3_PROCESS_NAME,
    is_process_running,
)
from .platform_support.game_discovery import (
    is_likely_steam_kh3_root_dir,
)
from .platform_support.path_opening import open_path
from .platform_support.save_discovery import (
    is_kh3_auto_save_dir,
    is_kh3_save_dir_dynamic_root,
    resolve_kh3_save_dir_for_root,
    resolve_kh3_save_dir_input,
)
from .platform_support.steam_cloud import (
    detect_kh3_steam_cloud_state,
    disable_kh3_steam_cloud,
)
from .RuntimeProfiler import PythonProfileScope, configure_python_profiler
from .transport.pipe_transport import transport_for

RUNTIME_DISPLAY_SAVE_SLOT_FILE = "runtime_display_save_slot.json"

KH3_SAVE_SEED_ASSOCIATIONS_KEY = seed_guard_support.KH3_SAVE_SEED_ASSOCIATIONS_KEY
KH3_SAVE_SEED_GUARD_VERSION = seed_guard_support.KH3_SAVE_SEED_GUARD_VERSION
ItemSyncInput = item_sync_support.ItemSyncInput
ItemSyncService = item_sync_support.ItemSyncService
DeathLinkService = deathlink_support.DeathLinkService
SaveManagementService = save_service_support.SaveManagementService
SeedGuardService = seed_guard_support.SeedGuardService
SeedPolicyService = seed_policy_support.SeedPolicyService
BridgeInitializationInput = bridge_sync_support.BridgeInitializationInput
BridgeSyncService = bridge_sync_support.BridgeSyncService
BridgeObservationState = bridge_sync_support.BridgeObservationState
GameStateSyncInput = bridge_sync_support.GameStateSyncInput
ObservationResetInput = bridge_sync_support.ObservationResetInput
BridgeCommandInput = client_command_support.BridgeCommandInput
ClientCommandAction = client_command_support.ClientCommandAction
ClientCommandActionKind = client_command_support.ClientCommandActionKind
ClientCommandKind = client_command_support.ClientCommandKind
ClientCommandPlan = client_command_support.ClientCommandPlan
ClientCommandService = client_command_support.ClientCommandService
FacadeCommandInput = client_command_support.FacadeCommandInput
ClientTransportService = client_transport_support.ClientTransportService
ConnectionPreparationInput = client_transport_support.ConnectionPreparationInput
LocationTransportDiagnosticInput = client_transport_support.LocationTransportDiagnosticInput
OutgoingMessageInput = client_transport_support.OutgoingMessageInput

KH3_LOCATION_CHECK_TRANSPORT_LOG_FILE = client_transport_support.KH3_LOCATION_CHECK_TRANSPORT_LOG_FILE
KH3_LOCATION_CHECK_TRANSPORT_STATE_FILE = client_transport_support.KH3_LOCATION_CHECK_TRANSPORT_STATE_FILE
KH3_STEAM_CLOUD_WARNING = steam_cloud_support.KH3_STEAM_CLOUD_WARNING
KH3_STEAM_CLOUD_UNKNOWN_WARNING = steam_cloud_support.KH3_STEAM_CLOUD_UNKNOWN_WARNING
KH3_STEAM_CLOUD_ACKNOWLEDGED_KEY = steam_cloud_support.KH3_STEAM_CLOUD_ACKNOWLEDGED_KEY
KH3_STEAM_CLOUD_CONFIRMATION_TEXT = steam_cloud_support.KH3_STEAM_CLOUD_CONFIRMATION_TEXT


class KH3CommandProcessor(ClientCommandProcessor):
    """Expose KH3-specific commands through the shared AP command processor."""

    ctx: "KH3Context"

    def _cmd_connect(self, address: str = "") -> bool:
        """Connect to a MultiWorld Server."""
        if address:
            self.ctx.server_address = None
            self.ctx.username = None
            self.ctx.password = None
        elif not self.ctx.server_address:
            self.output("Please specify an address.")
            return False
        if (
            (warning := self.ctx.build_installed_seed_pak_guard_message())
            and not getattr(self.ctx, "ui", None)
            and not self.ctx.has_kh3_seed_container_source()
        ):
            self.output(warning)
        Utils.async_start(self.ctx.connect(address if address else None), name="connecting")
        return True

    def _cmd_kh3_path(self) -> None:
        """Print the current KH3 bridge directory."""
        if self.ctx.bridge_dir is None:
            self.output("KH3 bridge directory is not initialized yet. Connect to a slot first.")
            return
        self.output(f"KH3 bridge directory: {self.ctx.bridge_dir}")

    def _cmd_launch(self) -> None:
        """Launch KH3 using the same action as the Launch KH3 button."""
        self.ctx.launch_kh3_game()
        self.output("KH3 launch requested.")

    def _cmd_gameflow(self, name: str = "", value: str = "") -> bool:
        """Read /gameflow <name>, or set and verify /gameflow <name> <integer>."""
        return self.ctx._get_recovery_command_service().gameflow(name, value)

    def _cmd_mapjump(self, mapname: str = "", playerstart: str = "") -> bool:
        """Warp with /mapjump <mapname or /Game/... path> <playerstart>."""
        return self.ctx._get_recovery_command_service().mapjump(mapname, playerstart)

    def _cmd_resync(self) -> None:
        """Rewrite all KH3 bridge files from the current Archipelago state."""
        if self.ctx.bridge_dir is None:
            self.output("KH3 bridge directory is not initialized yet. Connect to a slot first.")
            return
        self.ctx.invalidate_bridge_item_cache()
        self.ctx.write_bridge_files()
        self.output("KH3 bridge rewrite requested.")

    def _cmd_deathlink(self) -> bool:
        """Toggle DeathLink on or off, saving the choice for the current seed."""
        deathlink_enabled = "DeathLink" not in self.ctx.tags
        bridge_dir = getattr(self.ctx, "bridge_dir", None)
        if bridge_dir is not None:
            _, amnesty = deathlink_settings.read_settings(bridge_dir, self.ctx.slot_data)
            deathlink_settings.write_settings(bridge_dir, deathlink_enabled, amnesty)
        Utils.async_start(
            self.ctx.update_death_link(deathlink_enabled),
            name="KH3DeathLinkUpdate",
        )
        self.output(f"DeathLink {'enabled' if deathlink_enabled else 'disabled'}.")
        return True

    def _cmd_gameover(self) -> None:
        """Request a normal KH3 game-over through the UE4SS runtime bridge."""
        if self.ctx.bridge_dir is None:
            self.output("KH3 bridge directory is not initialized yet. Connect to a slot first.")
            return

        self.ctx.bridge_dir.mkdir(parents=True, exist_ok=True)
        request_id = f"manual-gameover-{int(time.time() * 1000)}"
        result = KH3BridgeSession(self.ctx.bridge_dir).queue_deathlink_game_over(
            {
                "time": time.time(),
                "source": self.ctx.player_names.get(self.ctx.slot, self.ctx.auth) or "manual-test",
                "cause": "Manual KH3 game-over test",
            },
            manual=True,
        )
        self.output(f"Queued KH3 normal game-over request: {result.get('request_id') or request_id}")

    def _cmd_deathlink_test(self) -> None:
        """Alias for /gameover while testing DeathLink."""
        self._cmd_gameover()


class KH3Context(CommonContext):
    """Compose KH3 client services while preserving the CommonContext facade API."""

    KH3_STEAM_CLOUD_CONFIRMATION_TEXT = KH3_STEAM_CLOUD_CONFIRMATION_TEXT
    command_processor = KH3CommandProcessor
    game = "Kingdom Hearts III"
    items_handling = 0b111

    def __init__(
        self,
        server_address: str | None,
        password: str | None,
        bridge_root: str | None = None,
        *,
        integrated_bridge: bool = True,
        kh3_dir: str | None = None,
        save_dir: str | None = None,
        ue4ss_log: str | None = None,
        probe_config: str | None = None,
        kh3_mods_dir: str | None = None,
        bridge_poll_interval: float = 1.0,
    ):
        super().__init__(server_address, password)
        self.bridge_root_override = Path(bridge_root).expanduser().resolve() if bridge_root else None
        self.integrated_bridge_enabled = integrated_bridge
        self._apply_initial_paths(
            resolve_client_paths(
                kh3_dir=kh3_dir,
                save_dir=save_dir,
                ue4ss_log=ue4ss_log,
                probe_config=probe_config,
                mods_dir=kh3_mods_dir,
                persisted_save_dir=Utils.persistent_load().get("kh3_client", {}).get("save_dir"),
            )
        )
        self.bridge_poll_interval = bridge_poll_interval
        persistent_kh3 = Utils.persistent_load().get("kh3_client", {})
        self.auto_delete_old_kh3_runs = persistent_kh3.get("auto_delete_old_kh3_runs") is True
        self.steam_cloud_disabled_acknowledged = persistent_kh3.get(KH3_STEAM_CLOUD_ACKNOWLEDGED_KEY) is True
        self.ignore_unverified_save_seed_warnings = bool(
            persistent_kh3.get("ignore_unverified_save_seed_warnings", False)
        )
        self.integrated_bridge_activity_event = threading.Event()
        self.kh3_run_action_running = False
        self.kh3_run_action_label = ""
        self.kh3_seed_bootstrap_pending = False
        self.kh3_auth_inferred_from_installed_pak = False
        self.kh3_run_connection_slot_name = ""
        self.kh3_active_connection_profile_run_id: str | None = None
        self.kh3_room_pre_auth_blocked = False
        self.kh3_invalid_slot_recovery_pending = False
        self.kh3_connected_room_url: str | None = None
        self.kh3_received_items_snapshot_ready = False
        self.bridge_dir: Path | None = None
        self.offline_seed_name: str | None = None
        self.slot_data: dict[str, Any] = {}
        self.location_key_to_id: dict[str, int] = {}
        self.location_id_to_bridge_key: dict[int, str] = {}
        self.location_id_to_display_name: dict[int, str] = {}
        self.location_name_to_display_name: dict[str, str] = {}
        self.last_processed_game_state_seq = -1
        self.last_processed_game_state_file_signature: tuple[int, int] | None = None
        self.last_processed_bridge_notification_seq = 0
        self.last_processed_client_command_seq = 0
        self.poptracker_sync_service = PopTrackerSyncService()
        self.last_pak_status_warning = ""
        self.last_save_seed_status_warning = ""
        self.save_seed_mismatch_active = False
        self.kh3_restart_required_seed_id: str | None = None
        self.kh3_check_reporting_enabled = False
        self.goal_status_sent = False
        self.client_status_presenter = ClientStatusPresenter(self)
        self.status_snapshot_service = self._create_status_snapshot_service()
        self.runtime_artifact_service = RuntimeArtifactService()
        self.client_transport_service = self._create_client_transport_service()
        self.client_command_service = self._create_client_command_service()
        self.client_notification_service = self._create_client_notification_service()
        self.item_sync_service = self._create_item_sync_service()
        self.secret_report_hint_service = SecretReportHintService()
        self.deathlink_service = self._create_deathlink_service()
        self.seed_guard_service = SeedGuardService(self)
        self.save_management_service = SaveManagementService(
            self,
            process_running=lambda: is_process_running(KH3_PROCESS_NAME),
        )
        self.run_manager_service = self._create_run_manager_service()
        self.seed_import_service = self._create_seed_import_service()
        self.platform_seed_download_service = self._create_platform_seed_download_service()
        self.seed_policy_service = self._create_seed_policy_service()
        self.lifecycle_service = self._create_lifecycle_service()
        self.bridge_sync_service = self._create_bridge_sync_service()
        self.offline_bridge_service = self._create_offline_bridge_service()

    def _apply_initial_paths(self, paths: ClientPaths) -> None:
        self.kh3_dir = paths.kh3_dir
        self.bridge_save_dir = paths.save_dir
        self.bridge_ue4ss_log = paths.ue4ss_log
        self.probe_config_path = paths.probe_config
        self.kh3_mods_dir = paths.mods_dir
        self.save_dir_override = paths.save_dir_override
        self.save_dir_dynamic_root_override = paths.dynamic_save_root_override
        self.ue4ss_log_override = paths.ue4ss_log_override
        self.probe_config_override = paths.probe_config_override
        self.kh3_mods_dir_override = paths.mods_dir_override

    def _get_runtime_artifact_service(self) -> RuntimeArtifactService:
        service = self.__dict__.get("runtime_artifact_service")
        if not isinstance(service, RuntimeArtifactService):
            service = RuntimeArtifactService()
            self.runtime_artifact_service = service
        return service

    def _create_client_command_service(self) -> ClientCommandService:
        return ClientCommandService(self._load_bridge_payload)

    def _create_client_transport_service(self) -> ClientTransportService:
        return ClientTransportService(
            protocol_name=BRIDGE_PROTOCOL_NAME,
            protocol_version=BRIDGE_PROTOCOL_VERSION,
            payload_reader=load_optional_json_view,
            validate_protocol=validate_protocol_payload,
            protocol_error=BridgeProtocolError,
        )

    def _get_client_transport_service(self) -> ClientTransportService:
        service = self.__dict__.get("client_transport_service")
        if not isinstance(service, ClientTransportService):
            service = self._create_client_transport_service()
            self.client_transport_service = service
        return service

    def _get_bridge_publisher(self) -> OrderedBridgePublisher:
        publisher = self.__dict__.get("bridge_publisher")
        if publisher is None:
            publisher = OrderedBridgePublisher(self._get_bridge_sync_service().publish, logger.warning)
            self.bridge_publisher = publisher
        return publisher

    async def flush_bridge_publications(self) -> None:
        publisher = self.__dict__.get("bridge_publisher")
        if publisher is not None:
            await publisher.flush()

    def invalidate_bridge_item_cache(self) -> None:
        self._get_item_sync_service().invalidate_items()
        publisher = self.__dict__.get("bridge_publisher")
        if publisher is not None:
            publisher.invalidate_slot_data()

    def _get_recovery_command_service(self) -> RecoveryCommandService:
        service = self.__dict__.get("recovery_command_service")
        if service is None:
            service = self.recovery_command_service = RecoveryCommandService(self, logger.info)
        return service

    def _get_client_command_service(self) -> ClientCommandService:
        service = self.__dict__.get("client_command_service")
        if not isinstance(service, ClientCommandService):
            service = self._create_client_command_service()
            self.client_command_service = service
        return service

    def _create_status_snapshot_service(self) -> ClientStatusSnapshotService:
        return ClientStatusSnapshotService(
            presenter=self._get_client_status_presenter(),
            protocol_payload_reader=self._load_bridge_payload,
            sidecar_payload_reader=self._load_bridge_sidecar_payload,
            latest_save_load_reader=lambda: (self._load_bridge_sidecar_payload("runtime_reconciliation_state.json") or {}).get("last_save_load_event"),
            current_save_slot_file=RUNTIME_CURRENT_SAVE_SLOT_FILE,
            display_save_slot_file=RUNTIME_DISPLAY_SAVE_SLOT_FILE,
        )

    def _get_status_snapshot_service(self) -> ClientStatusSnapshotService:
        service = self.__dict__.get("status_snapshot_service")
        if not isinstance(service, ClientStatusSnapshotService):
            service = self._create_status_snapshot_service()
            self.status_snapshot_service = service
        return service

    def _create_lifecycle_service(self) -> BridgeLifecycleService:
        return BridgeLifecycleService(
            self,
            server_loop=server_loop,
            bridge_watcher=bridge_watcher,
            integrated_bridge_worker=self._run_integrated_bridge_worker,
            log_info=logger.info,
            log_warning=logger.warning,
            log_exception=logger.exception,
            state=self._lifecycle_state(),
        )

    def _get_lifecycle_service(self) -> BridgeLifecycleService:
        service = self.__dict__.get("lifecycle_service")
        if not isinstance(service, BridgeLifecycleService):
            service = self._create_lifecycle_service()
            self.lifecycle_service = service
        return service

    def _create_bridge_sync_service(self) -> BridgeSyncService:
        return BridgeSyncService(
            protocol_name=BRIDGE_PROTOCOL_NAME,
            protocol_version=BRIDGE_PROTOCOL_VERSION,
            load_optional_json=load_optional_json_file,
            poll_json=load_optional_json_file_once,
            validate_protocol=validate_protocol_payload,
            validate_slot_data=validate_slot_data_payload,
            protocol_error=BridgeProtocolError,
            atomic_write_json=atomic_write_json,
            safe_name=Utils.get_file_safe_name,
            configure_profiler=lambda bridge_dir: configure_python_profiler(bridge_dir, log_func=logger.info),
            mark_existing_notifications=self.mark_existing_bridge_notifications_processed,
            installed_pak_compatible=self.is_installed_pak_compatible,
            build_installed_pak_status=self.build_installed_pak_status,
            refresh_save_seed_guard=self.refresh_save_seed_guard,
            build_save_seed_status=self.build_save_seed_status,
            record_locations=lambda location_ids: self.locations_checked.update(location_ids),
            send_msgs=self.send_msgs,
            publish_bridge_files=self.write_bridge_files,
            profile_scope=PythonProfileScope,
            log_info=logger.info,
            log_warning=logger.warning,
            goal_status=ClientStatus.CLIENT_GOAL,
            state=self._bridge_observation_state(),
        )

    def _get_bridge_sync_service(self) -> BridgeSyncService:
        service = self.__dict__.get("bridge_sync_service")
        if not isinstance(service, BridgeSyncService):
            service = self._create_bridge_sync_service()
            self.bridge_sync_service = service
        return service

    def _create_offline_bridge_service(self) -> OfflineBridgeService:
        return OfflineBridgeService(
            protocol_name=BRIDGE_PROTOCOL_NAME,
            protocol_version=BRIDGE_PROTOCOL_VERSION,
            world_version=KH3_WORLD_VERSION,
            seed_pak_pattern=KH3_AP_SEED_PAK_PATTERN,
            list_pak_paths=lambda mods_dir: list(mods_dir.glob("*.pak")) if mods_dir.is_dir() else [],
            modified_time=lambda path: path.stat().st_mtime,
            load_installed_metadata=lambda mods_dir, expected_seed: load_installed_kh3_ap_seed_metadata(
                mods_dir,
                expected_seed=expected_seed,
                metadata_cache_path=seed_pak_metadata_cache_path(),
            ),
            infer_slot_name_from_pak=infer_kh3_ap_slot_name_from_pak_name,
            validate_slot_data=validate_slot_data_payload,
            validate_protocol=validate_protocol_payload,
            protocol_error=BridgeProtocolError,
            load_optional_json=load_optional_json_file,
            load_cached_items=lambda bridge_dir: self._get_item_sync_service().load_cached_payload(
                bridge_dir,
                expected_seed=getattr(self, "slot_data", {}).get("kh3_seed"),
            ),
            atomic_write_json=atomic_write_json,
            create_directory=lambda path: path.mkdir(parents=True, exist_ok=True),
            delete_file=safe_unlink,
            safe_name=Utils.get_file_safe_name,
            extract_seed_id=self.extract_seed_id,
            log_info=logger.info,
        )

    def _get_offline_bridge_service(self) -> OfflineBridgeService:
        service = self.__dict__.get("offline_bridge_service")
        if not isinstance(service, OfflineBridgeService):
            service = self._create_offline_bridge_service()
            self.offline_bridge_service = service
        return service

    def _bridge_observation_state(self) -> BridgeObservationState:
        service = self.__dict__.get("bridge_sync_service")
        if isinstance(service, BridgeSyncService):
            self._kh3_observation_state = service.state
            return service.state
        state = self.__dict__.get("_kh3_observation_state")
        if state is None:
            state = self._kh3_observation_state = BridgeObservationState()
        return state

    @property
    def last_processed_game_state_seq(self) -> int:
        return self._bridge_observation_state().last_sequence

    @last_processed_game_state_seq.setter
    def last_processed_game_state_seq(self, value: int) -> None:
        self._bridge_observation_state().last_sequence = int(value)

    @property
    def last_processed_game_state_file_signature(self) -> tuple[int, int] | None:
        return self._bridge_observation_state().last_file_signature

    @last_processed_game_state_file_signature.setter
    def last_processed_game_state_file_signature(self, value: tuple[int, int] | None) -> None:
        self._bridge_observation_state().last_file_signature = value

    @property
    def goal_status_sent(self) -> bool:
        return self._bridge_observation_state().goal_reported

    @goal_status_sent.setter
    def goal_status_sent(self, value: bool) -> None:
        self._bridge_observation_state().goal_reported = bool(value)

    def _lifecycle_state(self) -> LifecycleState:
        service = self.__dict__.get("lifecycle_service")
        if isinstance(service, BridgeLifecycleService):
            self._kh3_lifecycle_state = service.state
            return service.state
        state = self.__dict__.get("_kh3_lifecycle_state")
        if state is None:
            state = self._kh3_lifecycle_state = LifecycleState()
        return state

    @property
    def integrated_bridge_task(self) -> asyncio.Task[None] | None:
        return self._lifecycle_state().integrated_bridge_task

    @integrated_bridge_task.setter
    def integrated_bridge_task(self, value: asyncio.Task[None] | None) -> None:
        self._lifecycle_state().integrated_bridge_task = value

    @property
    def integrated_bridge_stop_event(self) -> threading.Event | None:
        return self._lifecycle_state().integrated_bridge_stop_event

    @integrated_bridge_stop_event.setter
    def integrated_bridge_stop_event(self, value: threading.Event | None) -> None:
        self._lifecycle_state().integrated_bridge_stop_event = value

    @property
    def integrated_bridge_dir(self) -> Path | None:
        return self._lifecycle_state().integrated_bridge_dir

    @integrated_bridge_dir.setter
    def integrated_bridge_dir(self, value: Path | None) -> None:
        self._lifecycle_state().integrated_bridge_dir = value

    @property
    def integrated_bridge_save_dir(self) -> Path | None:
        return self._lifecycle_state().integrated_bridge_save_dir

    @integrated_bridge_save_dir.setter
    def integrated_bridge_save_dir(self, value: Path | None) -> None:
        self._lifecycle_state().integrated_bridge_save_dir = value

    def _notification_state(self) -> NotificationState:
        service = self.__dict__.get("client_notification_service")
        if isinstance(service, ClientNotificationService):
            self._kh3_notification_state = service.state
            return service.state
        state = self.__dict__.get("_kh3_notification_state")
        if state is None:
            state = self._kh3_notification_state = NotificationState()
        return state

    @property
    def last_processed_bridge_notification_seq(self) -> int:
        return self._notification_state().last_bridge_notification_seq

    @last_processed_bridge_notification_seq.setter
    def last_processed_bridge_notification_seq(self, value: int) -> None:
        self._notification_state().last_bridge_notification_seq = int(value or 0)


    def _create_client_notification_service(self) -> ClientNotificationService:
        return ClientNotificationService(
            self,
            present_print_json=self._present_notification_print_json,
            load_optional_json=load_optional_json_file,
            poll_json=lambda path: self._get_client_transport_service().load_sidecar_payload(
                path.parent,
                path.name,
                read_only=True,
            ),
            validate_protocol=validate_protocol_payload,
            protocol_error=BridgeProtocolError,
            log_info=lambda *args: logger.info(*args),
            log_warning=lambda *args: logger.warning(*args),
            state=self._notification_state(),
        )

    def _get_client_notification_service(self) -> ClientNotificationService:
        service = self.__dict__.get("client_notification_service")
        if not isinstance(service, ClientNotificationService):
            service = self._create_client_notification_service()
            self.client_notification_service = service
        return service

    def _present_notification_print_json(self, args: dict[str, Any]) -> None:
        super().on_print_json(args)

    def _create_item_sync_service(self) -> ItemSyncService:
        return ItemSyncService(
            protocol_name=BRIDGE_PROTOCOL_NAME,
            protocol_version=BRIDGE_PROTOCOL_VERSION,
            load_optional_json=load_optional_json_file,
            validate_protocol=validate_protocol_payload,
            protocol_error=BridgeProtocolError,
            resolve_item_display_name=resolve_item_display_name,
            log_warning=lambda *args: logger.warning(*args),
        )

    def _get_item_sync_service(self) -> ItemSyncService:
        service = self.__dict__.get("item_sync_service")
        if not isinstance(service, ItemSyncService):
            service = self._create_item_sync_service()
            self.item_sync_service = service
        return service

    def _get_secret_report_hint_service(self) -> SecretReportHintService:
        service = self.__dict__.get("secret_report_hint_service")
        if not isinstance(service, SecretReportHintService):
            service = SecretReportHintService()
            self.secret_report_hint_service = service
        return service


    def _create_deathlink_service(self) -> DeathLinkService:
        return DeathLinkService(
            send_death=self.send_death,
            deathlink_enabled=lambda: "DeathLink" in getattr(self, "tags", set()),
            has_player=lambda: self.slot is not None and self.slot in getattr(self, "player_names", {}),
            server_connected=lambda: bool(self.server and self.server.socket and not self.server.socket.closed),
            log_info=lambda *args: logger.info(*args),
            log_warning=lambda *args: logger.warning(*args),
            log_exception=lambda *args: logger.exception(*args),
            read_settings=lambda bridge_dir: deathlink_settings.read_settings(
                bridge_dir, getattr(self, "slot_data", {})
            ),
            update_enabled=self.update_death_link,
        )

    def _get_deathlink_service(self) -> DeathLinkService:
        service = self.__dict__.get("deathlink_service")
        if not isinstance(service, DeathLinkService):
            service = self._create_deathlink_service()
            self.deathlink_service = service
        return service

    def on_deathlink(self, data: dict[str, Any]) -> None:
        super().on_deathlink(data)
        self._get_deathlink_service().handle_incoming(self.bridge_dir, data)

    def mark_existing_runtime_game_over_processed(self) -> None:
        self._get_deathlink_service().mark_existing_game_over_processed(self.bridge_dir)

    async def handle_runtime_deathlink_game_over(self) -> None:
        await self._get_deathlink_service().handle_runtime_game_over(self.bridge_dir)

    def rebuild_location_display_indexes(self) -> None:
        self._get_client_notification_service().rebuild_location_display_indexes()

    def on_print_json(self, args: dict) -> None:
        self._get_client_notification_service().deliver_print_json(args)

    def configure_probe_for_current_bridge(self) -> None:
        self._create_runtime_artifact_executor().configure_probe(self.probe_config_path)

    def _get_steam_cloud_service(self) -> steam_cloud_support.SteamCloudClientService:
        service = getattr(self, "_steam_cloud_service", None)
        if service is None:
            service = steam_cloud_support.SteamCloudClientService(
                steam_cloud_support.SteamCloudCallbacks(
                    detect=lambda root: detect_kh3_steam_cloud_state(root),
                    disable=lambda root: disable_kh3_steam_cloud(root),
                    load_settings=lambda: Utils.persistent_load().get("kh3_client", {}),
                    store_acknowledgement=lambda value: Utils.persistent_store(
                        "kh3_client",
                        KH3_STEAM_CLOUD_ACKNOWLEDGED_KEY,
                        value,
                    ),
                    print_json=lambda payload: self.on_print_json(payload),
                    warn=lambda: self.warn_about_steam_cloud_if_needed(),
                )
            )
            self._steam_cloud_service = service
        return service

    @property
    def steam_cloud_disabled_acknowledged(self) -> bool:
        return self._get_steam_cloud_service().acknowledged

    @steam_cloud_disabled_acknowledged.setter
    def steam_cloud_disabled_acknowledged(self, value: bool) -> None:
        self._get_steam_cloud_service().acknowledged = value

    def warn_about_steam_cloud_if_needed(self) -> bool:
        return self._get_steam_cloud_service().warn(self.kh3_dir)

    def disable_steam_cloud_during_patch_game(self) -> bool:
        return self._get_steam_cloud_service().disable_for_patch(self.kh3_dir)

    async def confirm_steam_cloud_disabled_before_connect(self) -> bool:
        prompt = getattr(getattr(self, "ui", None), "prompt_steam_cloud_disabled_confirmation", None)
        return await self._get_steam_cloud_service().confirm(getattr(self, "kh3_dir", None), prompt)

    def set_kh3_dir(self, kh3_dir: str | Path, *, persist: bool = False) -> None:
        paths = resolve_game_root_paths(
            kh3_dir,
            ue4ss_log=getattr(self, "bridge_ue4ss_log", None),
            probe_config=getattr(self, "probe_config_path", None),
            mods_dir=getattr(self, "kh3_mods_dir", None),
            ue4ss_log_override=self.ue4ss_log_override,
            probe_config_override=self.probe_config_override,
            mods_dir_override=self.kh3_mods_dir_override,
        )
        new_root = paths.root
        if new_root != getattr(self, "kh3_dir", None):
            self.kh3_active_connection_profile_run_id = None
            self.kh3_run_connection_slot_name = ""
            presenter = self.__dict__.get("client_status_presenter")
            if presenter is not None:
                presenter.invalidate_runtime_status_cache()
                presenter.invalidate_goa_status_cache()
        self.kh3_dir = new_root
        self.bridge_ue4ss_log = paths.ue4ss_log
        self.probe_config_path = paths.probe_config
        self.kh3_mods_dir = paths.mods_dir
        save_dir_decision = self._get_seed_policy_service().select_save_directory_for_game_root(
            new_root,
            current_save_dir=self.bridge_save_dir,
            save_dir_override=self.save_dir_override,
            dynamic_root_override=getattr(self, "save_dir_dynamic_root_override", False),
        )
        if save_dir_decision is not None:
            self._set_save_directory_state(save_dir_decision)
        if persist:
            Utils.persistent_store("kh3_client", "kh3_dir", str(new_root))
            if save_dir_decision is not None:
                Utils.persistent_store("kh3_client", "save_dir", save_dir_decision.persisted_value)
        logger.info("KH3 directory set to: %s", new_root)
        if save_dir_decision is not None:
            logger.info(save_dir_decision.log_message)
        self.warn_about_steam_cloud_if_needed()
        if self.bridge_dir is None:
            self.try_initialize_offline_bridge_from_installed_pak()

    def set_kh3_save_dir(self, save_dir: str | Path, *, persist: bool = False) -> None:
        self._apply_save_directory_decision(
            self._get_seed_policy_service().select_save_directory(save_dir), persist=persist
        )

    def clear_kh3_save_dir_override(self, *, persist: bool = False) -> None:
        self._apply_save_directory_decision(
            self._get_seed_policy_service().clear_save_directory(self.kh3_dir), persist=persist
        )

    def _set_save_directory_state(self, decision: seed_policy_support.SaveDirectoryDecision) -> None:
        self.bridge_save_dir = decision.save_dir
        self.save_dir_override = decision.override
        self.save_dir_dynamic_root_override = decision.dynamic_root_override

    def _apply_save_directory_decision(
        self, decision: seed_policy_support.SaveDirectoryDecision, *, persist: bool
    ) -> None:
        self._set_save_directory_state(decision)
        if persist:
            Utils.persistent_store("kh3_client", "save_dir", decision.persisted_value)
        logger.info(decision.log_message)
        self._schedule_integrated_bridge_restart_for_save_directory_change()

    def _schedule_integrated_bridge_restart_for_save_directory_change(self) -> None:
        self._get_lifecycle_service().request_save_directory_restart(
            SaveDirectoryRestartCallbacks(
                enabled=lambda: self.integrated_bridge_enabled,
                bridge=lambda: self.bridge_dir,
                game_running=lambda: is_process_running(KH3_PROCESS_NAME),
                wait_shutdown=self.wait_for_integrated_bridge_shutdown,
                start_bridge=self.start_integrated_bridge,
                save_dir=lambda: self.bridge_save_dir,
                schedule=lambda coro: Utils.async_start(coro, name="KH3SaveDirectoryBridgeRestart"),
            )
        )

    @staticmethod
    def auto_display_save_root_for_save_dir(save_dir: Path | str) -> Path:
        return SaveManagementService.auto_display_save_root_for_save_dir(save_dir)

    def display_kh3_save_dir(self) -> Path:
        return self._get_save_management_service().display_kh3_save_dir()

    def _get_save_management_service(self) -> SaveManagementService:
        service = getattr(self, "save_management_service", None)
        if not isinstance(service, SaveManagementService):
            service = SaveManagementService(
                self,
                process_running=lambda: is_process_running(KH3_PROCESS_NAME),
            )
            self.save_management_service = service
        return service

    def kh3_run_library_root(self) -> Path:
        return Path(Utils.user_path("kh3", "runs")).resolve()

    def kh3_bridge_root(self) -> Path:
        return (self.bridge_root_override or Path(Utils.user_path("kh3", "bridge"))).resolve()

    def kh3_generated_pak_root(self) -> Path:
        return Path(Utils.user_path("kh3", "generated-paks")).resolve()

    def _create_run_manager_service(self) -> KH3RunManagerService:
        return KH3RunManagerService(
            run_root=self.kh3_run_library_root,
            bridge_root=self.kh3_bridge_root,
            mods_dir=lambda: self.kh3_mods_dir,
            save_dir=lambda: self.bridge_save_dir,
            process_running=lambda: is_process_running(KH3_PROCESS_NAME),
            platform=lambda: "steam" if is_likely_steam_kh3_root_dir(self.kh3_dir) else "egs",
            legacy_platforms=lambda: SeedGuardService.legacy_run_platforms(
                Utils.persistent_load().get("kh3_client", {}),
            ),
        )

    def _get_run_manager_service(self) -> KH3RunManagerService:
        service = self.__dict__.get("run_manager_service")
        if not isinstance(service, KH3RunManagerService):
            service = self._create_run_manager_service()
            self.run_manager_service = service
        return service

    def _create_seed_import_service(self) -> KH3SeedImportService:
        return KH3SeedImportService(
            run_manager=self._get_run_manager_service(),
            mods_dir=lambda: self.kh3_mods_dir,
            generated_root=self.kh3_generated_pak_root,
            process_running=lambda: is_process_running(KH3_PROCESS_NAME),
            unidentified_save_preparer=(
                self._get_save_management_service().preserve_unidentified_saves_before_ap_install
            ),
        )

    def _get_seed_import_service(self) -> KH3SeedImportService:
        service = self.__dict__.get("seed_import_service")
        if not isinstance(service, KH3SeedImportService):
            service = self._create_seed_import_service()
            self.seed_import_service = service
        return service

    def _create_platform_seed_download_service(self) -> KH3PlatformSeedDownloadService:
        return KH3PlatformSeedDownloadService(
            download_root=lambda: self.kh3_generated_pak_root() / "hosted-downloads",
        )

    def _get_platform_seed_download_service(self) -> KH3PlatformSeedDownloadService:
        service = self.__dict__.get("platform_seed_download_service")
        if not isinstance(service, KH3PlatformSeedDownloadService):
            service = self._create_platform_seed_download_service()
            self.platform_seed_download_service = service
        return service

    def list_kh3_runs(self, *, force_refresh: bool = False) -> list[KH3RunInfo]:
        runs = self._get_run_manager_service().list_runs(force_refresh=force_refresh)
        self._observe_active_kh3_run_connection_profile(runs)
        return runs

    def import_kh3_run_source(
        self,
        source_path: Path | str,
        *,
        progress: Callable[[str], None] | None = None,
        server_address: str | None = None,
        connection_slot_name: str | None = None,
        room_url: str | None = None,
    ) -> KH3SeedImportResult:
        return self._get_seed_import_service().import_source(
            source_path,
            progress=progress,
            server_address=server_address,
            connection_slot_name=connection_slot_name,
            room_url=room_url,
        )

    def delete_kh3_run(
        self,
        run_id: str,
        *,
        allow_active: bool = False,
        save_dir_override: Path | str | None = None,
        active_save_seed_id: str | None = None,
        active_save_run_id: str | None = None,
    ) -> KH3RunDeleteResult:
        return self._get_run_manager_service().delete_run(
            run_id,
            active_bridge_dir=self.bridge_dir,
            allow_active=allow_active,
            save_dir_override=save_dir_override,
            active_save_seed_id=active_save_seed_id,
            active_save_run_id=active_save_run_id,
        )

    def open_kh3_run_library(self) -> None:
        open_path(self.kh3_run_library_root(), description="KH3 managed run library", create_directory=True)

    def request_import_kh3_run_pak(
        self,
        pak_path: Path | str,
        *,
        slot_name: str | None = None,
        server: str | None = None,
        port: str | None = None,
        room_url: str | None = None,
    ) -> None:
        Utils.async_start(
            self._import_kh3_run_pak_action(
                pak_path,
                slot_name=slot_name,
                server=server,
                port=port,
                room_url=room_url,
            ),
            name="KH3RunImport",
        )

    def has_kh3_seed_container_source(self) -> bool:
        try:
            return self._get_seed_import_service().has_container_source()
        except OSError:
            return False

    def request_activate_kh3_run(self, run_id: str) -> None:
        Utils.async_start(self._activate_kh3_run_action(run_id), name="KH3RunActivate")

    def request_update_kh3_run_connection_profile(
        self,
        run_id: str,
        *,
        slot_name: str,
        server: str,
        port: str,
        room_url: str,
        show_activity: bool = True,
    ) -> None:
        Utils.async_start(
            self._update_kh3_run_connection_profile_action(
                run_id,
                slot_name=slot_name,
                server=server,
                port=port,
                room_url=room_url,
                show_activity=show_activity,
            ),
            name="KH3RunConnectionProfile",
        )

    def request_delete_kh3_run(self, run_id: str) -> None:
        Utils.async_start(self._delete_kh3_run_action(run_id), name="KH3RunDelete")

    def request_delete_kh3_runs(self, run_ids: tuple[str, ...]) -> None:
        Utils.async_start(self._delete_kh3_runs_action(run_ids), name="KH3RunSelectedDelete")

    def request_delete_inactive_kh3_runs(self, run_ids: tuple[str, ...], active_run_id: str) -> None:
        Utils.async_start(
            self._delete_inactive_kh3_runs_action(run_ids, active_run_id),
            name="KH3RunBulkDelete",
        )

    def set_auto_delete_old_kh3_runs(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == getattr(self, "auto_delete_old_kh3_runs", False):
            return
        self.auto_delete_old_kh3_runs = enabled
        Utils.persistent_store("kh3_client", "auto_delete_old_kh3_runs", enabled)

    def _create_run_pruning_service(self) -> RunPruningService:
        return RunPruningService(
            manager=lambda: self._get_run_manager_service(),
            callbacks=RunPruneCallbacks(
                selection=self._kh3_run_selection,
                set_status=self._set_kh3_run_action_status,
                auto_enabled=lambda: self.auto_delete_old_kh3_runs,
            ),
        )

    async def _auto_delete_old_kh3_runs_after_start(self, active_run_id: str) -> None:
        """Prune stored runs after a successful start, while its action lock is held."""
        if not getattr(self, "auto_delete_old_kh3_runs", False):
            return
        if not getattr(self, "kh3_run_action_running", False):
            return
        await self._create_run_pruning_service().automatic(active_run_id)

    async def _delete_inactive_kh3_runs_action(
        self, run_ids: tuple[str, ...], active_run_id: str, *, current_platform_only: bool = True,
    ) -> None:
        if not run_ids or not self._begin_kh3_run_action("Deleting inactive KH3 runs..."):
            return
        try:
            await self._create_run_pruning_service().selected(
                run_ids, active_run_id, current_platform_only=current_platform_only,
            )
        finally:
            self._finish_kh3_run_action()

    @staticmethod
    def _connection_slot_name_for_run(run: KH3RunInfo) -> str:
        return run.effective_slot_name

    def _observe_active_kh3_run_connection_profile(self, runs: list[KH3RunInfo]) -> None:
        active_run = next((run for run in runs if run.active and run.managed), None)
        if active_run is None:
            if getattr(self, "kh3_active_connection_profile_run_id", None) is not None:
                self.kh3_active_connection_profile_run_id = None
                self.kh3_run_connection_slot_name = ""
            return
        if getattr(self, "kh3_active_connection_profile_run_id", None) == active_run.run_id:
            return
        self._apply_active_kh3_run_connection_profile(active_run)

    def _set_active_kh3_run_profile(self, profile: KH3RunInfo | KH3RunConnectionProfile) -> None:
        self.kh3_active_connection_profile_run_id = profile.run_id
        self.kh3_run_connection_slot_name = str(profile.connection_slot_name or "").strip()

    def _apply_active_kh3_run_connection_profile(
        self,
        profile: KH3RunInfo | KH3RunConnectionProfile,
    ) -> None:
        self._set_active_kh3_run_profile(profile)
        if getattr(self, "server", None) is None:
            self.auth = profile.effective_slot_name
            self._apply_kh3_run_server_address(profile)

    def _apply_edited_kh3_run_connection_profile(self, updated: KH3RunInfo) -> None:
        self._apply_active_kh3_run_connection_profile(updated)
        if getattr(self, "server", None) is not None:
            ui = getattr(self, "ui", None)
            if ui is not None:
                ui.update_address_bar(updated.server_address)
            logger.info("The edited KH3 connection profile will be used on the next reconnect.")

    async def _update_kh3_run_connection_profile_action(
        self,
        run_id: str,
        *,
        slot_name: str,
        server: str,
        port: str,
        room_url: str,
        show_activity: bool = True,
    ) -> None:
        service = RunConnectionService(
            manager=lambda: self._get_run_manager_service(),
            callbacks=RunConnectionCallbacks(
                begin=self._begin_kh3_run_action,
                finish=self._finish_kh3_run_action,
                is_busy=lambda: bool(getattr(self, "kh3_run_action_running", False)),
                busy_label=lambda: getattr(self, "kh3_run_action_label", ""),
                apply_active=self._apply_edited_kh3_run_connection_profile,
            ),
        )
        await service.update(
            run_id, slot_name=slot_name, server=server, port=port, room_url=room_url, show_activity=show_activity
        )

    def connected_kh3_seed_pak_path(self) -> tuple[Path, str] | None:
        expected_seed = self.expected_seed_id()
        installed = self.installed_kh3_ap_seed_paks()
        if expected_seed is None or len(installed) != 1:
            return None
        pak = installed[0]
        installed_seed = SeedGuardService.extract_seed_id(pak.get("seed"))
        raw_path = str(pak.get("path") or "").strip()
        if installed_seed != expected_seed or not raw_path:
            return None
        return Path(raw_path).expanduser().resolve(), expected_seed

    normalized_kh3_run_server_address = staticmethod(normalize_server_address)

    def request_auto_enroll_connected_kh3_run(self) -> None:
        selected = self.connected_kh3_seed_pak_path()
        if selected is None:
            return
        pak_path, expected_seed = selected
        server_address = self.normalized_kh3_run_server_address(self.server_address)
        room_url = self.kh3_room_page_url()
        connection_slot_name = str(getattr(self, "auth", None) or "").strip()
        Utils.async_start(
            self._auto_enroll_connected_kh3_run_action(
                pak_path,
                expected_seed,
                server_address,
                room_url,
                connection_slot_name,
            ),
            name="KH3RunAutoEnrollment",
        )

    def _begin_kh3_run_action(self, label: str) -> bool:
        if bool(getattr(self, "kh3_run_action_running", False)):
            logger.info("KH3 run action is already running: %s", getattr(self, "kh3_run_action_label", ""))
            return False
        self.kh3_run_action_running = True
        self._set_kh3_run_action_status(label)
        return True

    def _set_kh3_run_action_status(self, label: str) -> None:
        if not bool(getattr(self, "kh3_run_action_running", False)):
            return
        self.kh3_run_action_label = label
        logger.info("KH3 seed/run manager: %s", label)

    def _finish_kh3_run_action(self) -> None:
        self.kh3_run_action_running = False
        self.kh3_run_action_label = ""

    def _create_seed_preparation_service(self) -> SeedPreparationService:
        return SeedPreparationService(
            importer=self._get_seed_import_service,
            manager=self._get_run_manager_service,
            callbacks=SeedPreparationCallbacks(
                begin=self._begin_kh3_run_action,
                finish=self._finish_kh3_run_action,
                set_status=self._set_kh3_run_action_status,
                has_installed_pak=self.has_installed_kh3_ap_seed_pak,
                preferred_slot=lambda: getattr(self, "auth", None),
                import_source=self.import_kh3_run_source,
                apply_prepared=self._apply_prepared_seed_pak,
                ensure_companion=self._ensure_olympus_coliseum_reward_companion,
                cleanup_old_runs=self._auto_delete_old_kh3_runs_after_start,
                set_warning=lambda message: setattr(self, "last_pak_status_warning", message),
            ),
        )

    async def _import_kh3_run_pak_action(
        self,
        pak_path: Path | str,
        *,
        slot_name: str | None = None,
        server: str | None = None,
        port: str | None = None,
        room_url: str | None = None,
    ) -> None:
        await self._create_seed_preparation_service().import_source(
            pak_path,
            slot_name=slot_name,
            server=server,
            port=port,
            room_url=room_url,
        )

    def _apply_prepared_seed_pak(self, result: KH3SeedPreparationResult) -> bool:
        run = result.installed_run
        if run is None:
            return True
        self._commit_prepared_seed_save_ownership(result)
        connection_slot_name = self._connection_slot_name_for_run(run)
        self._set_active_kh3_run_profile(run)
        self.seed_name = None
        self.offline_seed_name = f"AP_{run.seed_id}"
        self.auth = connection_slot_name
        try:
            initialized = self.try_initialize_offline_bridge_from_installed_pak()
        except Exception as exc:
            initialized = False
            logger.warning("Generated KH3 seed pak was installed, but offline bridge setup failed: %s", exc)
        self.auth = connection_slot_name
        if not initialized:
            self.offline_seed_name = f"AP_{run.seed_id}"
        logger.info(
            "Generated, managed, and installed KH3 run %s (seed %s, player %s) from %s.",
            run.slot_name,
            run.seed_id,
            run.player,
            result.source_path,
        )
        if result.archived_source_path is not None:
            logger.info("Moved processed KH3 seed source out of ~mods to %s.", result.archived_source_path)
        for warning in result.warnings:
            logger.warning("KH3 seed preparation warning: %s", warning)
        return initialized

    def _clear_kh3_save_seed_guard_state(self) -> None:
        self.save_seed_mismatch_active = False
        self.last_save_seed_status_warning = ""
        self.kh3_restart_required_seed_id = None

    def _commit_prepared_seed_save_ownership(self, result: KH3SeedPreparationResult) -> None:
        """Commit the save-profile handoff performed by an automatic run activation."""

        run = result.installed_run
        save_dir = result.activated_save_dir
        if run is None or save_dir is None:
            return
        self.store_save_seed_associations_for_targets(
            [save_dir],
            run.seed_id,
            run_id=run.run_id,
        )
        self._clear_kh3_save_seed_guard_state()
        logger.info(
            "Associated the active KH3 save profile %s with prepared run %s (seed %s).",
            save_dir,
            run.slot_name,
            run.seed_id,
        )

    async def _prepare_missing_seed_pak(self, *, trigger: str) -> KH3SeedPreparationResult | None:
        return await self._create_seed_preparation_service().prepare_missing(trigger=trigger)

    async def _auto_enroll_connected_kh3_run_action(
        self,
        pak_path: Path,
        expected_seed: str,
        server_address: str | None,
        room_url: str | None = None,
        connection_slot_name: str | None = None,
    ) -> None:
        await self._create_seed_preparation_service().enroll(
            pak_path,
            expected_seed,
            server_address,
            room_url,
            connection_slot_name,
        )

    def _create_run_action_service(self) -> RunActionService:
        return RunActionService(
            run_manager=self._get_run_manager_service,
            game_running=lambda: is_process_running(KH3_PROCESS_NAME),
            client=RunActionCallbacks(
                set_status=self._set_kh3_run_action_status,
                active_saves=self._active_kh3_run_saves,
                stop_bridge=self._stop_kh3_run_bridge,
                restore_bridge=self._restore_kh3_run_bridge,
                select_run=self._select_activated_kh3_run,
                initialize_run=self._initialize_activated_kh3_run,
                retain_activated_run=self._retain_activated_run_identity_after_error,
                cleanup_old_runs=self._auto_delete_old_kh3_runs_after_start,
                show_switch_warning=self._show_kh3_run_switch_warning,
                is_connected=self._is_ap_connected,
                delete_run=self.delete_kh3_run,
                clear_deleted_run=self._clear_deleted_kh3_run,
            ),
        )

    def _kh3_run_selection(self) -> RunSelection:
        return RunSelection(self.bridge_dir, getattr(self, "kh3_active_connection_profile_run_id", None))

    def _active_kh3_run_saves(self) -> ActiveRunSaves:
        active_save_dir, _source = self._get_client_status_presenter().active_runtime_save_directory()
        save_dir = (active_save_dir or self.bridge_save_dir).expanduser().resolve()
        seed_id, _guard_version = self.save_seed_association_for_dir(save_dir)
        return ActiveRunSaves(save_dir, seed_id, self.save_run_association_for_dir(save_dir))

    async def _stop_kh3_run_bridge(self, *, disconnect: bool) -> None:
        if disconnect:
            await self.disconnect()
        else:
            self.stop_integrated_bridge()
        await self.wait_for_integrated_bridge_shutdown()

    def _restore_kh3_run_bridge(self, bridge_dir: Path) -> None:
        self.bridge_dir = bridge_dir
        self.start_integrated_bridge()

    def _show_kh3_run_switch_warning(self) -> None:
        warning = getattr(getattr(self, "ui", None), "show_run_switch_warning", None)
        if callable(warning):
            warning()

    def _select_activated_kh3_run(self, result: KH3RunActivationResult, save_dir: Path) -> None:
        self._apply_kh3_run_activation(result, save_dir)
        self._keep_kh3_run_selection_disconnected()

    def _initialize_activated_kh3_run(self, result: KH3RunActivationResult) -> bool:
        initialized = self.try_initialize_offline_bridge_from_installed_pak()
        self.auth = self._connection_slot_name_for_run(result.run)
        if not initialized:
            self.offline_seed_name = f"AP_{result.run.seed_id}"
            logger.warning(
                "Activated KH3 run %s, but its pak metadata could not initialize the offline bridge. "
                "Connecting to the matching AP room can initialize it later.",
                result.run.slot_name,
            )
        return initialized

    def _clear_deleted_kh3_run(self, run_id: str, save_dir: Path | None) -> None:
        if save_dir is not None:
            try:
                self.clear_save_seed_associations_for_targets([save_dir], expected_run_id=run_id)
            except Exception as exc:
                logger.warning("The run was deleted, but its saved profile association could not be cleared: %s", exc)
        self._apply_deleted_active_kh3_run()

    async def _activate_kh3_run_action(self, run_id: str) -> None:
        if not self._begin_kh3_run_action("Switching KH3 run..."):
            return
        try:
            await self._create_run_action_service().activate(run_id, self._kh3_run_selection())
        finally:
            self._finish_kh3_run_action()

    def _clear_kh3_run_location_state(self) -> None:
        self.location_key_to_id = {}
        self.location_id_to_bridge_key = {}
        self.location_id_to_display_name = {}
        self.location_name_to_display_name = {}
        self.locations_checked.clear()
        self.locations_scouted.clear()
        self.checked_locations.clear()
        self.missing_locations.clear()
        self.items_received = []
        self.kh3_check_reporting_enabled = False
        self.goal_status_sent = False
        self.save_seed_mismatch_active = False
        self.last_save_seed_status_warning = ""
        self.last_pak_status_warning = ""
        self.kh3_restart_required_seed_id = None
        self._get_client_transport_service().clear_payload_cache()

    def _apply_kh3_run_activation(self, result: KH3RunActivationResult, save_dir: Path) -> None:
        self.reset_server_state()
        self._set_active_kh3_run_profile(result.run)
        self._apply_kh3_run_server_address(result.run)
        self.bridge_dir = None
        self.offline_seed_name = None
        self.seed_name = None
        self.auth = self._connection_slot_name_for_run(result.run)
        self.slot_data = {}
        self._clear_kh3_run_location_state()
        self.store_save_seed_associations_for_targets(
            [save_dir],
            result.run.seed_id,
            run_id=result.run.run_id,
        )

    def _apply_kh3_run_server_address(self, run: KH3RunInfo | KH3RunConnectionProfile) -> None:
        remembered_address = str(run.server_address or "").strip()
        self.server_address = remembered_address or None
        self.username = None
        self.password = None
        ui = getattr(self, "ui", None)
        if ui is not None:
            ui.update_address_bar(remembered_address)
        if remembered_address:
            logger.info("Selected remembered AP server for %s: %s", run.slot_name, remembered_address)

    def _keep_kh3_run_selection_disconnected(self) -> None:
        """Prevent a run activation from inheriting or scheduling a server reconnect."""

        self.disconnected_intentionally = True
        if self.cancel_autoreconnect():
            logger.info("Cancelled AP auto-reconnect after selecting a KH3 run.")

    def _retain_activated_run_identity_after_error(self, result: KH3RunActivationResult) -> None:
        self._keep_kh3_run_selection_disconnected()
        self.bridge_dir = None
        self._set_active_kh3_run_profile(result.run)
        self.auth = self._connection_slot_name_for_run(result.run)
        self.offline_seed_name = f"AP_{result.run.seed_id}"
        self._apply_kh3_run_server_address(result.run)
        self.kh3_check_reporting_enabled = False
        logger.warning(
            "The KH3 files were switched successfully, but client reinitialization did not finish. "
            "Restart the KH3 client before connecting or launching the game."
        )

    async def _delete_kh3_run_action(self, run_id: str) -> None:
        await self._delete_kh3_runs_action((run_id,))

    async def _delete_kh3_runs_action(self, run_ids: tuple[str, ...]) -> None:
        run_ids = tuple(dict.fromkeys(run_ids))
        if not run_ids:
            return
        if self._is_ap_connected():
            try:
                runs = self._get_run_manager_service().list_runs(force_refresh=True)
            except Exception as exc:
                logger.warning("Could not read KH3 runs for deletion: %s", exc)
                return
            active = [run.run_id for run in runs if run.active]
            if len(active) != 1 or active[0] in run_ids:
                logger.warning("Disconnect from Archipelago before deleting the active KH3 run.")
                return
            # Explicit selections may span storefronts. Automatic cleanup and
            # Delete All Except Active retain their current-platform scope.
            await self._delete_inactive_kh3_runs_action(run_ids, active[0], current_platform_only=False)
            return
        if not self._begin_kh3_run_action("Deleting selected KH3 runs..."):
            return
        try:
            service = self._create_run_action_service()
            for index, run_id in enumerate(run_ids, 1):
                self._set_kh3_run_action_status(f"Deleting KH3 run {index}/{len(run_ids)}...")
                if not await service.delete(run_id, self._kh3_run_selection()):
                    if len(run_ids) > 1:
                        logger.warning("Stopped deleting selected KH3 runs after %s completed run(s).", index - 1)
                    break
        finally:
            self._finish_kh3_run_action()

    def _apply_deleted_active_kh3_run(self) -> None:
        """Clear only active AP runtime state after its local run has been permanently deleted."""

        self._keep_kh3_run_selection_disconnected()
        self.reset_server_state()
        self.bridge_dir = None
        self.offline_seed_name = None
        self.seed_name = None
        self.auth = None
        self.username = None
        self.slot_data = {}
        self.kh3_active_connection_profile_run_id = None
        self.kh3_run_connection_slot_name = ""
        self.kh3_auth_inferred_from_installed_pak = False
        self._clear_kh3_run_location_state()

    def _create_seed_policy_service(self) -> SeedPolicyService:
        return SeedPolicyService(
            seed_guard=self._get_seed_guard_service(),
            save_management=self._get_save_management_service(),
            mods_dir=lambda: self.kh3_mods_dir,
            installed_paks=self.installed_kh3_ap_seed_paks,
            process_running=lambda: is_process_running(KH3_PROCESS_NAME),
            load_persistent_kh3=lambda: Utils.persistent_load().get("kh3_client", {}),
            resolve_save_dir_input=lambda value: resolve_kh3_save_dir_input(value),
            resolve_save_dir_for_root=lambda root: resolve_kh3_save_dir_for_root(root),
            is_dynamic_save_root=lambda value: is_kh3_save_dir_dynamic_root(value),
            is_auto_save_dir=lambda value: is_kh3_auto_save_dir(value),
            log_info=logger.info,
            log_warning=logger.warning,
        )

    def _get_seed_policy_service(self) -> SeedPolicyService:
        service = self.__dict__.get("seed_policy_service")
        if not isinstance(service, SeedPolicyService):
            service = self._create_seed_policy_service()
            self.seed_policy_service = service
        return service

    def set_ignore_unverified_save_seed_warnings(self, enabled: bool, *, persist: bool = False) -> None:
        self.ignore_unverified_save_seed_warnings = bool(enabled)
        if self.ignore_unverified_save_seed_warnings:
            self.save_seed_mismatch_active = False
            self.last_save_seed_status_warning = ""
        if persist:
            Utils.persistent_store(
                "kh3_client",
                "ignore_unverified_save_seed_warnings",
                self.ignore_unverified_save_seed_warnings,
            )
        logger.info(
            "KH3 unverified save-folder warnings are %s.",
            "ignored" if self.ignore_unverified_save_seed_warnings else "enforced",
        )

    def _offline_bridge_initialization_input(self) -> OfflineBridgeInitializationInput:
        bridge_root = self.bridge_root_override or Path(Utils.user_path("kh3", "bridge"))
        return OfflineBridgeInitializationInput(
            current_bridge_dir=self.bridge_dir,
            bridge_root=bridge_root,
            mods_dir=self.kh3_mods_dir,
            expected_seed=self.expected_seed_id(),
            auth=self.auth,
            server_address=self.server_address,
            team=self.team,
            bridge_dir_name=self._active_kh3_bridge_dir_name(),
        )

    def _active_kh3_bridge_dir_name(self) -> str:
        run_id = str(getattr(self, "kh3_active_connection_profile_run_id", "") or "").strip()
        if not run_id:
            return ""
        try:
            run = self._get_run_manager_service().get_run(run_id)
            connected_seed = SeedGuardService.extract_seed_id(getattr(self, "seed_name", None))
            if connected_seed and connected_seed != run.seed_id:
                return ""
            if getattr(self, "slot", None) is not None and self.slot != run.player:
                return ""
            return run.bridge_dir_name
        except Exception:
            return ""

    def _apply_offline_bridge_initialization(self, result: OfflineBridgeInitializationResult | None) -> bool:
        if result is None:
            return False
        # Keep offline pak metadata separate from CommonContext.seed_name.
        # The base client treats seed_name as authoritative and refuses RoomInfo
        # from a different server before KH3 slot_data can be refreshed.
        self.offline_seed_name = result.offline_seed_name
        self.auth = result.auth
        self.slot_data = freeze_slot_location_catalog(result.slot_data)
        self._kh3_bridge_seed_scope = ItemSyncService.seed_scope(self.slot_data).get("kh3_seed")
        self._reconcile_olympus_coliseum_reward_companion()
        self.bridge_dir = result.bridge_dir
        self._get_client_transport_service().clear_payload_cache()
        configure_python_profiler(self.bridge_dir, log_func=logger.info)
        self.location_key_to_id = result.location_key_to_id
        self.location_id_to_bridge_key = result.location_id_to_bridge_key
        self.rebuild_location_display_indexes()
        preserve_bridge_observations = self.offline_bridge_matches_installed_metadata(result.metadata)
        self.write_offline_bridge_files(
            result.metadata,
            result.pak_path,
            preserve_previous_status=preserve_bridge_observations,
        )
        if preserve_bridge_observations:
            self.ensure_bridge_observation_state(reason="offline_bridge_initialized")
            self.mark_existing_bridge_notifications_processed()
        else:
            self.reset_bridge_observation_state(reason="offline_bridge_initialized")
        self.mark_existing_runtime_game_over_processed()
        self.configure_probe_for_current_bridge()
        # Installed pak metadata can belong to a new run while the active
        # save-sidecar directory still belongs to the previous run. Blocking
        # network checks alone is too late: the offline worker would import
        # those observations into the new seed's durable bridge first.
        if self.refresh_save_seed_guard():
            self.start_integrated_bridge()
        else:
            self.kh3_check_reporting_enabled = False
            logger.info("Deferred KH3 offline observations until the installed run's saves are activated.")
        logger.info("Initialized KH3 offline bridge from installed pak metadata: %s", result.pak_path)
        return True

    def try_initialize_offline_bridge_from_installed_pak(self) -> bool:
        result = self._get_offline_bridge_service().initialize(self._offline_bridge_initialization_input())
        return self._apply_offline_bridge_initialization(result)

    def _create_offline_startup_service(self) -> OfflineStartupService:
        return OfflineStartupService(
            OfflineStartupCallbacks(
                metadata_reader=lambda: self._get_offline_bridge_service().initialize,
                profile_reader=lambda: self._get_run_manager_service().active_connection_profile,
                still_current=lambda source: (
                    self.bridge_dir == source.current_bridge_dir
                    and self.seed_name is None
                    and getattr(self, "server", None) is None
                ),
                installed_paths=lambda: frozenset(
                    Path(str(pak.get("path") or "")).expanduser().resolve()
                    for pak in self.installed_kh3_ap_seed_paks()
                    if str(pak.get("path") or "").strip()
                ),
                enroll=lambda result: self._auto_enroll_connected_kh3_run_action(
                    result.pak_path, result.offline_seed_name, None
                ),
                apply_bridge=self._apply_offline_bridge_initialization,
                apply_profile=self._apply_active_kh3_run_connection_profile,
            )
        )

    async def initialize_offline_bridge_after_startup(self) -> bool:
        """Load installed-pak metadata off-thread after the first GUI task can draw."""
        source = self._offline_bridge_initialization_input()
        return await self._create_offline_startup_service().initialize(source)

    def infer_slot_name_from_installed_pak(self) -> str | None:
        return self._get_offline_bridge_service().infer_slot_name(
            InstalledPakDiscoveryInput(
                mods_dir=self.kh3_mods_dir,
                expected_seed=self.expected_seed_id(),
                bridge_dir=self.bridge_dir,
            )
        )

    def prepare_for_new_server_connection(self) -> None:
        sync = self.__dict__.get("bridge_sync_service")
        if sync is not None:
            sync.invalidate_pending_observation()
        connection_slot_name = str(getattr(self, "kh3_run_connection_slot_name", "") or "").strip()
        result = self._get_client_transport_service().plan_connection_preparation(
            ConnectionPreparationInput(
                auth=connection_slot_name or self.auth,
                inferred_slot_name=(None if connection_slot_name else self.infer_slot_name_from_installed_pak()),
            )
        )
        self.seed_name = result.seed_name
        self.kh3_check_reporting_enabled = result.check_reporting_enabled
        if result.clear_locations_checked:
            self.locations_checked.clear()
        if result.clear_locations_scouted:
            self.locations_scouted.clear()
        self.goal_status_sent = result.goal_status_sent
        self.last_processed_game_state_seq = result.last_processed_game_state_seq
        self.last_processed_game_state_file_signature = result.last_processed_game_state_file_signature
        self.save_seed_mismatch_active = result.save_seed_mismatch_active
        self.last_save_seed_status_warning = result.last_save_seed_status_warning
        if result.log_inferred_slot_name:
            logger.info("Using KH3 slot name from installed AP pak: %s", result.inferred_slot_name)
        self.auth = result.auth
        self.kh3_auth_inferred_from_installed_pak = bool(
            not connection_slot_name
            and result.inferred_slot_name
            and result.auth
            and result.inferred_slot_name.casefold() == result.auth.casefold()
        )

    def _show_kh3_seed_bootstrap_warning(self, message: str) -> None:
        self.last_pak_status_warning = message
        logger.warning(message)
        if getattr(self, "ui", None):
            self.on_print_json(
                {
                    "cmd": "PrintJSON",
                    "data": [
                        {
                            "text": message,
                            "type": "color",
                            "color": "yellow",
                        }
                    ],
                }
            )

    def _connection_flow_state(self) -> ConnectionState:
        return ConnectionState(
            auth=getattr(self, "auth", None),
            username=getattr(self, "username", None),
            password=getattr(self, "password", None),
            managed_slot_name=str(getattr(self, "kh3_run_connection_slot_name", "") or "").strip(),
            bootstrap_pending=bool(getattr(self, "kh3_seed_bootstrap_pending", False)),
            pre_auth_blocked=bool(getattr(self, "kh3_room_pre_auth_blocked", False)),
        )

    def _reset_kh3_connection_attempt(self) -> None:
        self.kh3_seed_bootstrap_pending = False
        self.kh3_auth_inferred_from_installed_pak = False
        self.kh3_room_pre_auth_blocked = False
        self.kh3_invalid_slot_recovery_pending = False

    def _clear_kh3_slot_prompt_profile(self) -> None:
        self.kh3_active_connection_profile_run_id = None
        self.kh3_run_connection_slot_name = ""
        self.auth = None

    def _apply_kh3_auth_selection(self, auth: str | None, inferred: bool) -> None:
        self.auth = auth
        self.kh3_auth_inferred_from_installed_pak = inferred

    def _create_connection_flow_service(self) -> ConnectionFlowService:
        return ConnectionFlowService(
            ConnectionFlowCallbacks(
                state=self._connection_flow_state,
                confirm_cloud=self.confirm_steam_cloud_disabled_before_connect,
                disconnect=self.disconnect,
                reset_attempt=self._reset_kh3_connection_attempt,
                prepare_seed=lambda: self._prepare_missing_seed_pak(trigger="connecting"),
                has_installed_pak=self.has_installed_kh3_ap_seed_pak,
                game_running=lambda: self._get_seed_import_service().process_running(),
                warn=self._show_kh3_seed_bootstrap_warning,
                prompt_slot=self._prompt_kh3_seed_bootstrap_slot_name,
                set_bootstrap=lambda value: setattr(self, "kh3_seed_bootstrap_pending", value),
                guard_pak=self.guard_installed_seed_pak_before_connect,
                prepare_connection=self.prepare_for_new_server_connection,
                start_server=lambda address: self._get_lifecycle_service().start_server(
                    address, task_name="server loop"
                ),
                clear_prompt_profile=self._clear_kh3_slot_prompt_profile,
                text_prompt=lambda: getattr(getattr(self, "ui", None), "prompt_text_input", None),
                set_auth=self._apply_kh3_auth_selection,
                clear_username=lambda: setattr(self, "username", None),
                get_username=self.get_username,
                infer_slot=self.infer_slot_name_from_installed_pak,
                send_connect=lambda: self.send_connect(game=self.game),
                suspend_run=lambda reason: self._suspend_installed_kh3_run_for_server(reason=reason),
                close_socket=self._close_current_server_socket,
                block_pre_auth=lambda: setattr(self, "kh3_room_pre_auth_blocked", True),
                allow_reconnect=lambda: setattr(self, "disconnected_intentionally", False),
                clear_recovery_pending=lambda: setattr(self, "kh3_invalid_slot_recovery_pending", False),
            )
        )

    async def _prompt_kh3_seed_bootstrap_slot_name(self) -> bool:
        return await self._create_connection_flow_service().prompt_slot()

    async def connect(self, address: str | None = None) -> None:
        await self._create_connection_flow_service().connect(address)

    def installed_seed_pak_mismatches_room(self, room_seed_name: Any) -> bool:
        room_seed_id = SeedGuardService.extract_seed_id(room_seed_name)
        installed = self.installed_kh3_ap_seed_paks()
        if room_seed_id is None or len(installed) != 1:
            return False
        installed_seed_id = SeedGuardService.extract_seed_id(installed[0].get("seed"))
        return installed_seed_id is not None and installed_seed_id != room_seed_id

    def installed_run_mismatches_connection_affinity(self) -> bool:
        """Detect the same pak/seed being used for a different hostname + login profile."""

        try:
            profile = self._get_run_manager_service().active_connection_profile()
        except Exception:
            return False
        if profile is None:
            return False
        current_slot = str(getattr(self, "auth", None) or profile.effective_slot_name or "").strip()
        previous_affinity = kh3_run_connection_affinity(
            profile.server_address,
            profile.effective_slot_name,
        )
        requested_affinity = kh3_run_connection_affinity(
            getattr(self, "server_address", None),
            current_slot,
        )
        return bool(previous_affinity and requested_affinity and previous_affinity != requested_affinity)

    def _create_connected_run_service(self) -> ConnectedRunService:
        return ConnectedRunService(
            self._get_run_manager_service,
            ConnectedRunCallbacks(
                begin=self._begin_kh3_run_action,
                finish=self._finish_kh3_run_action,
                warn=self._show_kh3_seed_bootstrap_warning,
                connected=lambda: getattr(self, "server", None) is not None and getattr(self, "slot", None) is not None,
                disconnect=self.disconnect,
                ensure_companion=self._ensure_olympus_coliseum_reward_companion,
                cleanup_old_runs=self._auto_delete_old_kh3_runs_after_start,
                finish_setup=self._finish_connected_kh3_setup,
            ),
        )

    def _apply_suspended_kh3_run(self, result: KH3RunSuspensionResult, save_dir: Path) -> None:
        self.bridge_dir = None
        self.offline_seed_name = None
        self.auth = None
        self.username = None
        self.slot_data = {}
        self.kh3_active_connection_profile_run_id = None
        self.kh3_run_connection_slot_name = ""
        self.kh3_auth_inferred_from_installed_pak = False
        save_run = result.save_run or result.run
        self.store_save_seed_associations_for_targets([save_dir], save_run.seed_id, run_id=save_run.run_id)

    async def _suspend_installed_kh3_run_for_server(self, *, reason: str) -> bool:
        return await self._create_connected_run_service().suspend(
            reason=reason,
            suspension=SuspensionCallbacks(
                bridge_dir=lambda: self.bridge_dir,
                saves=self._active_kh3_run_saves,
                game_running=lambda: is_process_running(KH3_PROCESS_NAME),
                stop_bridge=self.stop_integrated_bridge,
                wait_bridge=self.wait_for_integrated_bridge_shutdown,
                restore_bridge=self._restore_kh3_run_bridge,
                apply=self._apply_suspended_kh3_run,
            ),
        )

    async def _close_current_server_socket(self) -> None:
        endpoint = getattr(self, "server", None)
        socket = getattr(endpoint, "socket", None)
        if socket is not None and not getattr(socket, "closed", False):
            await socket.close()

    async def on_room_info_before_auth(self, args: dict) -> None:
        self._observe_kh3_room_seed(args.get("seed_name"))
        await self._create_connection_flow_service().guard_room(
            seed_mismatch=self.installed_seed_pak_mismatches_room(self.seed_name),
            affinity_mismatch=self.installed_run_mismatches_connection_affinity(),
            seed_name=self.seed_name,
        )

    async def _recover_rejected_inferred_kh3_slot(self) -> None:
        await self._create_connection_flow_service().recover_rejected_slot()

    def event_invalid_slot(self) -> None:
        if (
            bool(getattr(self, "kh3_auth_inferred_from_installed_pak", False))
            and self.has_installed_kh3_ap_seed_pak()
            and not bool(getattr(self, "kh3_invalid_slot_recovery_pending", False))
        ):
            self.kh3_invalid_slot_recovery_pending = True
            Utils.async_start(
                self._recover_rejected_inferred_kh3_slot(),
                name="KH3InvalidInferredSlotRecovery",
            )
            return
        super().event_invalid_slot()

    def log_location_check_transport_event(
        self,
        event: str,
        *,
        location_check_msgs: list[dict[str, Any]] | None = None,
        locations: Any = None,
        reason: str | None = None,
        error: str | None = None,
        source_cmd: str | None = None,
    ) -> None:
        if self.bridge_dir is None:
            return
        self._get_client_transport_service().write_location_transport_diagnostic(
            self.bridge_dir,
            LocationTransportDiagnosticInput(
                event=event,
                recorded_at_utc=datetime.now(timezone.utc),
                location_id_to_bridge_key=self.location_id_to_bridge_key,
                last_processed_game_state_seq=self.last_processed_game_state_seq,
                check_reporting_enabled=bool(getattr(self, "kh3_check_reporting_enabled", False)),
                connected=self._is_ap_connected(),
                server_address=self.server_address,
                team=self.team,
                slot=self.slot,
                location_check_messages=tuple(location_check_msgs) if location_check_msgs is not None else None,
                locations=locations,
                reason=reason,
                error=error,
                source_cmd=source_cmd,
            ),
        )

    async def send_msgs(self, msgs: list[Any]) -> None:
        await self._get_client_transport_service().send_messages(
            OutgoingMessageInput(
                messages=tuple(msgs),
                check_reporting_enabled=bool(getattr(self, "kh3_check_reporting_enabled", False)),
                goal_status=ClientStatus.CLIENT_GOAL,
            ),
            sender=super().send_msgs,
            record_event=self.log_location_check_transport_event,
        )

    def offline_bridge_matches_installed_metadata(self, metadata: dict[str, Any]) -> bool:
        if self.bridge_dir is None:
            return False
        return self._get_offline_bridge_service().offline_bridge_matches(metadata, self.bridge_dir)

    def write_offline_bridge_files(
        self,
        metadata: dict[str, Any],
        pak_path: Path,
        *,
        preserve_previous_status: bool = False,
    ) -> None:
        if self.bridge_dir is None:
            return
        source = OfflineBridgeInitializationInput(
            current_bridge_dir=None,
            bridge_root=self.bridge_dir.parent,
            mods_dir=Path(),
            expected_seed=None,
            auth=self.auth,
            server_address=self.server_address,
            team=self.team,
        )
        self._get_offline_bridge_service().write_offline_files(
            source=source,
            metadata=metadata,
            pak_path=pak_path,
            bridge_dir=self.bridge_dir,
            seed_name=self.offline_seed_name or metadata.get("seed"),
            slot_data=self.slot_data,
            location_count=len(self.location_key_to_id),
            preserve_previous_status=preserve_previous_status,
        )

    def reset_bridge_observation_state(self, *, reason: str, goal_complete: bool = False) -> None:
        if self.bridge_dir is None:
            return
        publisher = self.__dict__.get("bridge_publisher")
        if publisher is not None:
            publisher.invalidate_slot_data()
        self._get_bridge_sync_service().reset_observation_state(
            ObservationResetInput(
                bridge_dir=self.bridge_dir,
                reason=reason,
                checked_locations=self.checked_locations,
                locations_checked=self.locations_checked,
                location_id_to_bridge_key=self.location_id_to_bridge_key,
                goal_complete=goal_complete,
            )
        )

    def mark_existing_bridge_notifications_processed(self) -> None:
        self._get_client_notification_service().mark_existing_bridge_notifications_processed()


    def ensure_bridge_observation_state(self, *, reason: str) -> None:
        if self.bridge_dir is None:
            return
        self._get_bridge_sync_service().ensure_observation_state(
            ObservationResetInput(
                bridge_dir=self.bridge_dir,
                reason=reason,
                checked_locations=getattr(self, "checked_locations", set()),
                locations_checked=getattr(self, "locations_checked", set()),
                location_id_to_bridge_key=self.location_id_to_bridge_key,
            )
        )

    @staticmethod
    def extract_seed_id(seed_name: Any) -> str | None:
        return SeedGuardService.extract_seed_id(seed_name)

    def expected_seed_id(self) -> str | None:
        return self._get_seed_guard_service().expected_seed_id()

    @staticmethod
    def save_seed_scope_key(save_dir: Path | str) -> str:
        return SeedGuardService.save_seed_scope_key(save_dir)

    @staticmethod
    def save_seed_scope_label(save_dir: Path | str) -> str:
        return SeedGuardService.save_seed_scope_label(save_dir)

    @classmethod
    def load_save_seed_associations(cls, persistent_kh3: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return SeedGuardService.load_save_seed_associations(persistent_kh3)

    def _get_seed_guard_service(self) -> SeedGuardService:
        service = getattr(self, "seed_guard_service", None)
        if not isinstance(service, SeedGuardService):
            service = SeedGuardService(self)
            self.seed_guard_service = service
        return service

    def save_seed_association_for_dir(
        self,
        save_dir: Path | str,
        persistent_kh3: dict[str, Any] | None = None,
    ) -> tuple[str | None, int]:
        return self._get_seed_guard_service().save_seed_association_for_dir(save_dir, persistent_kh3)

    def save_run_association_for_dir(
        self,
        save_dir: Path | str,
        persistent_kh3: dict[str, Any] | None = None,
    ) -> str | None:
        return self._get_seed_guard_service().save_run_association_for_dir(save_dir, persistent_kh3)

    def store_save_seed_associations_for_targets(
        self,
        targets: list[Path],
        seed_id: str,
        run_id: str | None = None,
    ) -> None:
        self._get_seed_guard_service().store_save_seed_associations_for_targets(
            targets,
            seed_id,
            run_id=run_id,
        )

    def clear_save_seed_associations_for_targets(
        self,
        targets: list[Path],
        *,
        expected_run_id: str | None = None,
    ) -> None:
        self._get_seed_guard_service().clear_save_seed_associations_for_targets(
            targets,
            expected_run_id=expected_run_id,
        )

    def installed_kh3_ap_seed_paks(self) -> list[dict[str, Any]]:
        return self._get_offline_bridge_service().discover_installed_paks(
            InstalledPakDiscoveryInput(
                mods_dir=self.kh3_mods_dir,
                expected_seed=None,
                bridge_dir=getattr(self, "bridge_dir", None),
            )
        )

    def has_installed_kh3_ap_seed_pak(self) -> bool:
        return bool(self.installed_kh3_ap_seed_paks())

    def build_missing_installed_seed_pak_message(self) -> str:
        return self._get_seed_policy_service().build_missing_installed_seed_pak_message()

    def build_installed_seed_pak_guard_message(self) -> str:
        return self._get_seed_policy_service().build_installed_seed_pak_guard_message(
            self.installed_kh3_ap_seed_paks(),
        )

    def guard_installed_seed_pak_before_connect(self) -> bool:
        result = self._get_seed_policy_service().guard_installed_pak_before_connect(
            self.installed_kh3_ap_seed_paks(),
        )
        if result.warning:
            self.last_pak_status_warning = result.warning
            if getattr(self, "ui", None):
                self.on_print_json(
                    {
                        "cmd": "PrintJSON",
                        "data": [
                            {
                                "text": result.warning,
                                "type": "color",
                                "color": "yellow",
                            }
                        ],
                    }
                )
        return result.allowed

    def build_installed_pak_status(self) -> str:
        return self._get_seed_policy_service().installed_pak_decision().status

    def is_installed_pak_compatible(self) -> bool:
        return self._get_seed_policy_service().installed_pak_decision().compatible

    def warn_if_installed_pak_mismatch(self) -> None:
        self.last_pak_status_warning = self._get_seed_policy_service().warn_if_installed_pak_mismatch(
            self.last_pak_status_warning,
        )

    def build_save_seed_status(self) -> str:
        decision = self._get_seed_policy_service().build_save_seed_decision(
            restart_required_seed=getattr(self, "kh3_restart_required_seed_id", None),
            offline_seed_name=getattr(self, "offline_seed_name", None),
        )
        self.kh3_restart_required_seed_id = decision.restart_required_seed
        if (
            getattr(self, "ignore_unverified_save_seed_warnings", False)
            and decision.mismatch
            and decision.status.startswith("Unverified:")
        ):
            return f"Ignored by setting: {decision.status}"
        return decision.status

    def refresh_save_seed_guard(self) -> bool:
        result = self._get_seed_policy_service().refresh_save_seed_guard(
            restart_required_seed=getattr(self, "kh3_restart_required_seed_id", None),
            offline_seed_name=getattr(self, "offline_seed_name", None),
            connected_seed_name=self.seed_name,
            ignore_unverified_warning=getattr(self, "ignore_unverified_save_seed_warnings", False),
            last_warning=getattr(self, "last_save_seed_status_warning", ""),
        )
        self.save_seed_mismatch_active = result.mismatch
        self.last_save_seed_status_warning = result.warning
        self.kh3_restart_required_seed_id = result.restart_required_seed
        self.offline_seed_name = result.offline_seed_name
        return result.allowed

    def disconnect_for_seed_guard(self, reason: str, status: str) -> None:
        def clear_locations() -> None:
            self.locations_checked.clear()
            self.locations_scouted.clear()

        def reset_observations(reset_reason: str) -> None:
            self.reset_bridge_observation_state(reason=reset_reason)

        def schedule_disconnect() -> bool:
            try:
                asyncio.create_task(self.disconnect(), name="KH3SeedGuardDisconnect")
            except RuntimeError:
                return False
            return True

        result = self._get_seed_policy_service().disconnect_for_seed_guard(
            reason,
            status,
            restart_required_seed=getattr(self, "kh3_restart_required_seed_id", None),
            set_restart_required_seed=lambda seed: setattr(self, "kh3_restart_required_seed_id", seed),
            stop_bridge=self.stop_integrated_bridge,
            clear_locations=clear_locations,
            reset_observations=reset_observations,
            write_bridge_files=self.write_bridge_files,
            schedule_disconnect=schedule_disconnect,
        )
        self.kh3_restart_required_seed_id = result.restart_required_seed

        if reason == "save_seed_mismatch":
            recovery = getattr(getattr(self, "ui", None), "show_seed_guard_recovery", None)
            if callable(recovery):
                recovery(status=status, seed_id=self.expected_seed_id(), slot_name=self.auth)

    def start_integrated_bridge(self) -> None:
        self._bridge_observation_paused = False
        if not self.integrated_bridge_enabled or self.bridge_dir is None:
            return
        self._get_lifecycle_service().start_integrated_bridge(
            enabled=self.integrated_bridge_enabled,
            bridge_dir=self.bridge_dir,
            save_dir=self.bridge_save_dir,
        )

    def stop_integrated_bridge(self) -> None:
        service = self.__dict__.get("lifecycle_service")
        if isinstance(service, BridgeLifecycleService):
            service.stop_integrated_bridge()
        elif self.integrated_bridge_stop_event is not None:
            self.integrated_bridge_stop_event.set()

    async def wait_for_integrated_bridge_shutdown(self) -> None:
        self._bridge_observation_paused = True
        sync = self.__dict__.get("bridge_sync_service")
        if sync is not None:
            sync.invalidate_pending_observation()
        service = self.__dict__.get("lifecycle_service")
        if isinstance(service, BridgeLifecycleService):
            await service.wait_for_integrated_bridge_shutdown()
            await self.flush_bridge_publications()
            return
        self.stop_integrated_bridge()
        task = self.integrated_bridge_task
        if task is not None:
            try:
                await task
            except asyncio.CancelledError:
                pass
        await self.flush_bridge_publications()

    async def run_integrated_bridge(self, bridge_dir: Path, save_dir: Path, stop_event: threading.Event) -> None:
        await self._get_lifecycle_service().run_integrated_bridge(bridge_dir, save_dir, stop_event)

    def _run_integrated_bridge_worker(self, bridge_dir: Path, save_dir: Path, stop_event: threading.Event) -> int:
        return run_integrated_bridge_worker(
            bridge_dir,
            save_dir,
            stop_event,
            options=BridgeWorkerOptions(
                self.bridge_poll_interval, self.integrated_bridge_activity_event
            ),
            notify_pipe_activity=lambda: getattr(self, "pipe_activity_notify", lambda: None)(),
        )

    def _load_bridge_payload(self, file_name: str) -> dict[str, Any] | None:
        return self._get_client_transport_service().load_protocol_payload(self.bridge_dir, file_name, read_only=True)

    def _load_bridge_sidecar_payload(self, file_name: str) -> dict[str, Any] | None:
        payload = self._get_client_transport_service().load_sidecar_payload(self.bridge_dir, file_name, read_only=True)
        if file_name in NATIVE_RUNTIME_SNAPSHOT_SCHEMAS:
            return bound_runtime_snapshot(
                payload, NATIVE_RUNTIME_SNAPSHOT_SCHEMAS[file_name],
                self._load_bridge_payload("bridge_runtime_status.json"), getattr(self, "slot_data", {}),
            )
        return payload

    def _delete_bridge_file(self, file_name: str) -> None:
        self._get_offline_bridge_service().delete_bridge_file(self.bridge_dir, file_name)

    @staticmethod
    def delete_save_files(
        save_dir: Path,
        *,
        preserve_root: bool = True,
        archive_label: str | None = None,
        backup_current_save: bool = True,
    ) -> dict[str, Any]:
        return SaveManagementService.delete_save_files(
            save_dir,
            preserve_root=preserve_root,
            archive_label=archive_label,
            backup_current_save=backup_current_save,
        )

    @staticmethod
    def find_save_backup_dirs(save_dir: Path) -> list[Path]:
        return SaveManagementService.find_save_backup_dirs(save_dir)

    @staticmethod
    def delete_save_files_and_backups(
        save_dir: Path,
        *,
        archive_label: str | None = None,
        backup_current_save: bool = True,
    ) -> dict[str, Any]:
        return SaveManagementService.delete_save_files_and_backups(
            save_dir,
            archive_label=archive_label,
            backup_current_save=backup_current_save,
        )

    def backup_vanilla_save_files(self) -> dict[str, Any]:
        return self._get_save_management_service().backup_vanilla_save_files()

    def restore_vanilla_save_files(self) -> dict[str, Any]:
        return self._get_save_management_service().restore_vanilla_save_files()

    @staticmethod
    def summarize_save_directory(save_dir: Path) -> dict[str, int]:
        return SaveManagementService.summarize_save_directory(save_dir)

    @staticmethod
    def steam_sibling_save_dirs(save_dir: Path) -> list[Path]:
        return SaveManagementService.steam_sibling_save_dirs(save_dir)

    def should_clean_steam_sibling_save_dirs(self) -> bool:
        return self._get_save_management_service().should_clean_steam_sibling_save_dirs()

    def save_cleanup_targets(self, *, include_steam_siblings: bool = False) -> list[Path]:
        return self._get_save_management_service().save_cleanup_targets(
            include_steam_siblings=include_steam_siblings,
        )

    def uninstall_kh3_ap_files(self) -> None:
        self._apply_runtime_artifact_plan(self._get_runtime_artifact_service().plan_runtime_uninstall())

    def disconnect_from_ap_server_for_vanilla_restore(self) -> None:
        if not self._is_ap_connected():
            return
        logger.info("Disconnecting from Archipelago after restoring vanilla KH3.")
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            logger.info(
                "Could not schedule AP disconnect after restoring vanilla KH3 because no asyncio loop is running."
            )
            return
        Utils.async_start(self.disconnect(), name="KH3RestoreVanillaDisconnect")

    def _load_gui_status_payloads(self) -> dict[str, dict[str, Any]]:
        return dict(
            self._get_status_snapshot_service().load_inputs().as_presenter_payloads()
        )

    def _get_client_status_presenter(self) -> ClientStatusPresenter:
        presenter = getattr(self, "client_status_presenter", None)
        if not isinstance(presenter, ClientStatusPresenter):
            presenter = ClientStatusPresenter(self)
            self.client_status_presenter = presenter
        return presenter

    def open_bridge_dir(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.OPEN_BRIDGE_DIRECTORY,
                FacadeCommandInput(bridge_initialized=self.bridge_dir is not None),
            )
        )

    def open_kh3_mods_dir(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.OPEN_KH3_MODS_DIRECTORY,
            )
        )

    def download_goa_mod(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.DOWNLOAD_GOA_MOD,
            )
        )

    def goa_mod_status(self) -> dict[str, Any]:
        return goa_mod_install_status(
            self.kh3_mods_dir,
            cache_path=goa_mod_status_cache_path(),
            allow_network=False,
            allow_hash=False,
        )

    def refresh_goa_mod_status(self) -> dict[str, Any]:
        return goa_mod_install_status(
            self.kh3_mods_dir,
            cache_path=goa_mod_status_cache_path(),
            allow_network=True,
            allow_hash=True,
        )

    def has_goa_mod(self) -> bool:
        present = self.kh3_mods_dir.is_dir() and any(self.kh3_mods_dir.glob(KH3_GOA_MOD_PATTERN))
        return (
            self._get_runtime_artifact_service()
            .summarize_artifacts(
                ArtifactStatusInput(
                    goa_present=present,
                )
            )
            .goa_present
        )

    def backup_vanilla_saves_before_ap_install(self) -> None:
        self._get_save_management_service().backup_vanilla_saves_before_ap_install()

    def ensure_goa_mod_installed(self) -> None:
        logger.info("Checking Garden of Assemblage mod before/with KH3 runtime install.")
        self.download_goa_mod()

    def open_kh3_save_dir(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.OPEN_KH3_SAVE_DIRECTORY,
            )
        )

    def _launch_kh3_game_now(self) -> None:
        if not self._ensure_modloader_pak_priority():
            return
        if not launch_preparation_support.prepare_launch_files(self.kh3_dir):
            return
        self._reconcile_olympus_coliseum_reward_companion()
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.LAUNCH_KH3,
            )
        )

    def _ensure_modloader_pak_priority(self) -> bool:
        return launch_preparation_support.ensure_modloader_priority(
            self.kh3_mods_dir,
            game_running=lambda: is_process_running(KH3_PROCESS_NAME),
        )

    def _reconcile_olympus_coliseum_reward_companion(
        self,
        *,
        log_missing: bool = True,
    ) -> OlympusColiseumCompatResult | None:
        return launch_preparation_support.reconcile_reward_companion(
            getattr(self, "kh3_mods_dir", None),
            getattr(self, "slot_data", None),
            game_running=lambda: is_process_running(KH3_PROCESS_NAME),
            log_missing=log_missing,
        )

    def _ensure_olympus_coliseum_reward_companion(self) -> OlympusColiseumCompatResult | None:
        return launch_preparation_support.ensure_reward_companion(
            self.kh3_mods_dir,
            self.slot_data,
            game_running=lambda: is_process_running(KH3_PROCESS_NAME),
            set_status=self._set_kh3_run_action_status,
        )

    async def _prepare_and_launch_kh3_game(self) -> None:
        preparation = await self._prepare_missing_seed_pak(trigger="launching KH3")
        if preparation is None:
            return
        if preparation.installed_run is not None and not self.refresh_save_seed_guard():
            logger.warning(
                "KH3 was not launched because the generated seed pak is not safe for the active save folder: %s",
                self.build_save_seed_status(),
            )
            return
        self._launch_kh3_game_now()

    def launch_kh3_game(self) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            if self.has_kh3_seed_container_source() and not self.has_installed_kh3_ap_seed_pak():
                logger.warning(
                    "KH3 could not prepare the seed container because no client event loop is running. "
                    "Launch KH3 from the graphical client or import the seed source from Save Manager first."
                )
                return
            self._launch_kh3_game_now()
            return
        Utils.async_start(self._prepare_and_launch_kh3_game(), name="KH3PrepareAndLaunch")

    def _get_mom_client_service(self) -> MoMClientService:
        service = getattr(self, "_mom_client_service", None)
        if service is None:
            service = MoMClientService()
            self._mom_client_service = service
        return service

    @property
    def mom_launch_running(self) -> bool:
        return self._get_mom_client_service().launch_running

    @mom_launch_running.setter
    def mom_launch_running(self, value: bool) -> None:
        self._get_mom_client_service().launch_running = value

    def _get_mom_challenge_service(self):
        return self._get_mom_client_service().challenge(self.bridge_dir, getattr(self, "slot_data", {}))

    def _mom_client_route(self) -> MoMClientRoute:
        return MoMClientRoute(
            barrier_dir=Path(getattr(self, "mom_barrier_bridge_dir", self.bridge_dir)),
            slot=self.slot,
            seed_name=self.seed_name,
            checked_locations=frozenset(self.checked_locations),
        )

    def launch_mom_challenge(self, location_id: int) -> None:
        self._get_mom_client_service().launch(
            location_id,
            current=lambda: self._get_mom_challenge_service(),
            start_task=lambda task: Utils.async_start(task, name="KH3MoMChallengeLaunch"),
        )

    async def handle_mom_challenge_results(self) -> None:
        await self._get_mom_client_service().poll(
            current=lambda: self._get_mom_challenge_service(),
            route=self._mom_client_route,
            is_connected=self._is_ap_connected,
            launch=self.launch_mom_challenge,
            send=self.send_msgs,
        )

    def install_kh3_runtime_files(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.INSTALL_KH3_RUNTIME,
                FacadeCommandInput(game_running=is_process_running(KH3_PROCESS_NAME)),
            )
        )

    def _install_kh3_runtime_files(self) -> None:
        if not self._ensure_modloader_pak_priority():
            return
        self.disable_steam_cloud_during_patch_game()
        self._apply_runtime_artifact_plan(self._get_runtime_artifact_service().plan_runtime_install())

    def _apply_runtime_artifact_plan(self, plan: RuntimeArtifactPlan) -> None:
        self._create_runtime_artifact_executor().apply_plan(plan)

    def _create_runtime_artifact_executor(self) -> RuntimeArtifactExecutor:
        return RuntimeArtifactExecutor(
            self._get_runtime_artifact_service(),
            RuntimeArtifactCallbacks(
                root=lambda: self.kh3_dir,
                mods=lambda: self.kh3_mods_dir,
                bridge=lambda: self.bridge_dir,
                saves=lambda: self.bridge_save_dir,
                invalidate_runtime=lambda: self._get_client_status_presenter().invalidate_runtime_status_cache(),
                invalidate_goa=lambda: self._get_client_status_presenter().invalidate_goa_status_cache(),
                restore_vanilla=self.restore_vanilla_save_files,
                disconnect_after_restore=self.disconnect_from_ap_server_for_vanilla_restore,
                backup_vanilla=self.backup_vanilla_saves_before_ap_install,
                ensure_goa=self.ensure_goa_mod_installed,
                configure_probe=self.configure_probe_for_current_bridge,
            ),
        )

    def install_kh3_runtime_files_in_subprocess(self) -> None:
        self.install_kh3_runtime_files()

    def export_debug_bundle(self) -> None:
        self._apply_client_facade_plan(
            self._get_client_command_service().plan_facade_command(
                ClientCommandKind.EXPORT_DEBUG_BUNDLE,
            )
        )

    def capture_crash_dump(self) -> None:
        self._export_debug_bundle(capture_passive_dump=True)

    def _export_debug_bundle(self, *, capture_passive_dump: bool = False) -> None:
        result = export_kh3_debug_bundle(
            kh3_dir=self.kh3_dir,
            bridge_dir=self.bridge_dir,
            kh3_mods_dir=self.kh3_mods_dir,
            save_dir=self.bridge_save_dir,
            ue4ss_log=self.bridge_ue4ss_log,
            capture_passive_dump=capture_passive_dump,
        )
        bundle_path = Path(str(result.get("bundle_path") or ""))
        logger.info("KH3 debug bundle ready: %s", bundle_path)
        if bundle_path.parent.is_dir():
            try:
                Utils.open_file(bundle_path.parent)
            except Exception as exc:
                logger.info("Could not open KH3 debug bundle directory: %s", exc)

    def _create_client_command_executor(self) -> ClientCommandExecutor:
        return ClientCommandExecutor(
            CommandExecutionCallbacks(
                bridge=lambda: self.bridge_dir,
                root=lambda: self.kh3_dir,
                mods=lambda: self.kh3_mods_dir,
                saves=lambda: self.bridge_save_dir,
                probe_directory=lambda: self.probe_config_path.parent,
                write_bridge=self.write_bridge_files,
                delete_sidecar=self._delete_bridge_file,
                install_runtime=self._install_kh3_runtime_files,
                invalidate_goa=lambda: self._get_client_status_presenter().invalidate_goa_status_cache(),
                export_debug=self._export_debug_bundle,
                send=self.send_msgs,
                acknowledge=lambda sequence: setattr(self, "last_processed_client_command_seq", sequence),
            )
        )

    def _apply_client_facade_plan(self, plan: ClientCommandPlan) -> None:
        self._create_client_command_executor().apply_plan(plan)

    def run_gui(self) -> None:
        from .ClientGui import run_kh3_gui

        run_kh3_gui(self)

    def gui_error(self, title: str, text: Exception | str) -> Any | None:
        """Route CommonClient errors through the native frontend without loading Kivy."""
        if not self.ui:
            return None
        if self._messagebox:
            self._messagebox.dismiss()
        self._messagebox = self.ui.show_error(title, text)
        return self._messagebox

    def handle_connection_loss(self, msg: str) -> None:
        """Show expected network failures as the same readable modal and log message."""
        import socket
        import sys

        import websockets

        error = sys.exc_info()[1]
        if not isinstance(error, (OSError, websockets.InvalidURI, websockets.InvalidMessage)):
            super().handle_connection_loss(msg)
            return
        address = self.connection_attempt_address or self.server_address
        server = normalize_server_address(address)
        if server is None:
            # Keep malformed ports visible while omitting URI credentials and paths.
            server = str(address or "").split("://", 1)[-1].rsplit("@", 1)[-1].split("/", 1)[0]
        if isinstance(error, socket.gaierror):
            msg = "Could not resolve the server name."
        text = (f"Server: {server or 'No server address provided'}\n\n{msg}\n"
                "Check the server name or IP address and port, and make sure the server is running.")
        title = "Connection Error"
        logger.error("%s\n%s", title, text)
        self._messagebox_connection_loss = self.gui_error(title, text)

    async def connection_closed(self) -> None:
        await super().connection_closed()
        # Publish the outage even if no checks/items arrive to trigger another
        # refresh. Cached AP receipts remain available for offline gameplay.
        if self.bridge_dir is not None:
            publication = self.write_bridge_files()
            if publication is not None:
                await publication

    def reset_server_state(self) -> None:
        sync = self.__dict__.get("bridge_sync_service")
        if sync is not None:
            sync.invalidate_pending_observation()
        publisher = self.__dict__.get("bridge_publisher")
        if publisher is not None:
            publisher.invalidate_slot_data()
        super().reset_server_state()
        # Automatic reconnect bypasses connect()/prepare_for_new_server_connection.
        # Let the next RoomInfo reach KH3's run-preservation gate even if the
        # server was reseeded during the outage. Offline identity stays separate.
        self.seed_name = None
        self.kh3_check_reporting_enabled = False
        self.kh3_room_pre_auth_blocked = False
        self.kh3_connected_room_url = None
        self.kh3_received_items_snapshot_ready = False

    def _reset_connected_kh3_state(self, args: dict[str, Any]) -> None:
        from .SlotData import decode_slot_data

        runtime_slot_data = decode_slot_data(args.get("slot_data", {}))
        # Connected precedes the new server's index-zero ReceivedItems snapshot.
        self.items_received = []
        self.invalidate_bridge_item_cache()
        self.kh3_check_reporting_enabled = False
        self.kh3_received_items_snapshot_ready = False
        self._get_secret_report_hint_service().reset_for_connection()
        self.locations_checked.clear()
        self.locations_scouted.clear()
        self.goal_status_sent = False
        self._get_poptracker_sync_service().reset_emblems()
        self.kh3_connected_room_url = normalize_kh3_room_page_url(args.get("room_url"))
        self.slot_data = freeze_slot_location_catalog(
            kh3_slot_data_with_connected_room_url(
                runtime_slot_data,
                self.kh3_connected_room_url,
            )
        )

    def _initialize_connected_kh3_deathlink(self) -> None:
        enabled, _ = deathlink_settings.initialize_settings(self.bridge_dir, self.slot_data)
        Utils.async_start(self.update_death_link(enabled), name="KH3DeathLinkUpdate")

    def _schedule_connected_kh3_activation(self, args: dict[str, Any]) -> None:
        self.kh3_auto_activation_pending = True
        Utils.async_start(self._auto_activate_connected_kh3_run_action(args), name="KH3ConnectedRunActivation")

    def _create_connected_setup_service(self) -> ConnectedSetupService:
        return ConnectedSetupService(
            ConnectedSetupCallbacks(
                initialize_bridge=self.initialize_bridge,
                initialize_deathlink=self._initialize_connected_kh3_deathlink,
                record_checks=lambda locations: self.log_location_check_transport_event(
                    "location_checks_server_snapshot", locations=locations, source_cmd="Connected"
                ),
                publish=self.write_bridge_files,
                configure_probe=self.configure_probe_for_current_bridge,
                warn_pak=self.warn_if_installed_pak_mismatch,
                compatible_pak=self.is_installed_pak_compatible,
                pak_status=self.build_installed_pak_status,
                save_guard=self.refresh_save_seed_guard,
                disable_checks=lambda: setattr(self, "kh3_check_reporting_enabled", False),
                activation_pending=lambda: bool(getattr(self, "kh3_auto_activation_pending", False)),
                game_running=lambda: is_process_running(KH3_PROCESS_NAME),
                schedule_activation=self._schedule_connected_kh3_activation,
                save_status=self.build_save_seed_status,
                disconnect_guard=self.disconnect_for_seed_guard,
                enroll=self.request_auto_enroll_connected_kh3_run,
                enable_checks=lambda: setattr(self, "kh3_check_reporting_enabled", True),
                start_bridge=self.start_integrated_bridge,
            )
        )

    def _finish_connected_kh3_setup(self, args: dict[str, Any]) -> None:
        self._create_connected_setup_service().complete(args)

    def _connected_auto_activation_request(self) -> AutoActivationRequest:
        selected = self.connected_kh3_seed_pak_path()
        if selected is None:
            raise KH3RunManagerError("The installed seed pak changed before automatic activation.")
        pak_path, expected_seed = selected
        save_dir = self.bridge_save_dir.expanduser().resolve()
        save_seed, _guard_version = self.save_seed_association_for_dir(save_dir)
        return AutoActivationRequest(
            pak_path,
            expected_seed,
            self.slot,
            self.normalized_kh3_run_server_address(self.server_address),
            self.auth,
            self.kh3_room_page_url(),
            ActiveRunSaves(save_dir, save_seed, self.save_run_association_for_dir(save_dir)),
        )

    def _apply_auto_activated_connected_run(self, run: KH3RunInfo) -> None:
        self._set_active_kh3_run_profile(run)
        self.offline_seed_name = f"AP_{run.seed_id}"
        self._clear_kh3_save_seed_guard_state()
        self.reset_bridge_observation_state(reason="connected_run_auto_activation")

    async def _auto_activate_connected_kh3_run_action(self, args: dict[str, Any]) -> None:
        server = self.server
        identity = (self.seed_name, self.slot, self.auth)
        await self._create_connected_run_service().auto_activate(
            args,
            importer=self._get_seed_import_service,
            activation=AutoActivationCallbacks(
                still_connected=lambda: (
                    server is not None and self.server is server and identity == (self.seed_name, self.slot, self.auth)
                ),
                disable_checks=lambda: setattr(self, "kh3_check_reporting_enabled", False),
                wait_bridge=self.wait_for_integrated_bridge_shutdown,
                request=self._connected_auto_activation_request,
                remember_save_owner=lambda run, save_dir: self.store_save_seed_associations_for_targets(
                    [save_dir],
                    run.seed_id,
                    run_id=run.run_id,
                ),
                apply=self._apply_auto_activated_connected_run,
                disconnect_guard=lambda error: self.disconnect_for_seed_guard("save_seed_mismatch", error),
                clear_pending=lambda: setattr(self, "kh3_auto_activation_pending", False),
            ),
        )

    def _connected_kh3_platform_room_fallback_url(self) -> str | None:
        """Build a public room URL for metadata accidentally stamped with a Docker-only hostname."""

        return normalize_kh3_room_page_url(
            getattr(self, "kh3_connected_room_url", None)
        ) or kh3_platform_room_fallback_url(
            self.slot_data,
            getattr(self, "server_address", None),
        )

    def kh3_room_page_url(self) -> str | None:
        """Return an exact, validated room page URL published by the connected platform."""

        return normalize_kh3_room_page_url(
            getattr(self, "kh3_connected_room_url", None)
        ) or kh3_room_page_url_from_slot_data(
            self.slot_data,
            getattr(self, "server_address", None),
        )

    def open_kh3_room_page(self, room_url: str | None = None) -> bool:
        """Open an exact managed-run or connected room page in the user's default browser."""

        room_url = normalize_kh3_room_page_url(room_url) if room_url else self.kh3_room_page_url()
        return open_kh3_room_page_url(room_url)

    def _prepare_connected_kh3_seed(self) -> KH3SeedPreparationResult:
        service = ConnectedSeedService(self._get_seed_import_service, self._get_platform_seed_download_service)
        return service.prepare(
            ConnectedSeedRequest(
                slot_data=self.slot_data,
                server_address=str(getattr(self, "server_address", None) or ""),
                slot=getattr(self, "slot", None),
                slot_name=getattr(self, "auth", None),
                seed_name=getattr(self, "seed_name", None),
            ),
            resolve_saves=self._active_kh3_run_saves,
            fallback_room=self._connected_kh3_platform_room_fallback_url,
            progress=self._set_kh3_run_action_status,
        )

    def _apply_connected_seed_preparation(self, prepared: KH3SeedPreparationResult) -> None:
        run = prepared.installed_run
        self._set_active_kh3_run_profile(run)
        self._commit_prepared_seed_save_ownership(prepared)
        self.auth = self._connection_slot_name_for_run(run)
        self.offline_seed_name = f"AP_{run.seed_id}"
        self.kh3_seed_bootstrap_pending = False

    async def _bootstrap_connected_kh3_seed_action(self, args: dict[str, Any]) -> None:
        await self._create_connected_run_service().bootstrap(
            args,
            prepare=self._prepare_connected_kh3_seed,
            apply=self._apply_connected_seed_preparation,
        )

    async def _prepare_connected_olympus_coliseum_companion_action(self, args: dict[str, Any]) -> None:
        await self._create_connected_run_service().prepare_companion(args)

    async def server_auth(self, password_requested: bool = False) -> None:
        await self._create_connection_flow_service().authenticate(password_requested, parent_auth=super().server_auth)

    def _observe_kh3_room_seed(self, seed_name: Any) -> None:
        observation = self._get_seed_policy_service().observe_room_seed(
            seed_name, getattr(self, "kh3_restart_required_seed_id", None)
        )
        self.seed_name = observation.seed_name
        self.kh3_restart_required_seed_id = observation.restart_required_seed

    def _reset_kh3_authenticated_slot_state(self) -> None:
        self.kh3_auth_inferred_from_installed_pak = False
        self.kh3_invalid_slot_recovery_pending = False

    def _create_client_packet_service(self) -> ClientPacketService:
        return ClientPacketService(
            ClientPacketCallbacks(
                observe_room=self._observe_kh3_room_seed,
                reset_auth_recovery=self._reset_kh3_authenticated_slot_state,
                apply_connected=self._reset_connected_kh3_state,
                disable_checks=lambda: setattr(self, "kh3_check_reporting_enabled", False),
                warn=self._show_kh3_seed_bootstrap_warning,
                disconnect=self.disconnect,
                schedule=lambda coro, name: Utils.async_start(coro, name=name),
                bootstrap_pending=lambda: bool(getattr(self, "kh3_seed_bootstrap_pending", False)),
                bootstrap=self._bootstrap_connected_kh3_seed_action,
                companion=lambda: self._reconcile_olympus_coliseum_reward_companion(log_missing=False),
                prepare_companion=self._prepare_connected_olympus_coliseum_companion_action,
                finish_connected=self._finish_connected_kh3_setup,
                record_checks=lambda event, locations, command: self.log_location_check_transport_event(
                    event, locations=locations, source_cmd=command
                ),
                bridge=lambda: self.bridge_dir,
                publish=self.write_bridge_files,
                invalidate_items=self.invalidate_bridge_item_cache,
                mark_receipts_ready=lambda: setattr(self, "kh3_received_items_snapshot_ready", True),
                receive_items=lambda bridge: self._get_item_sync_service().handle_received_items(
                    bridge, refresh_bridge_files=self.write_bridge_files
                ),
            )
        )

    def on_package(self, cmd: str, args: dict[str, Any]) -> None:
        self._create_client_packet_service().handle(cmd, args)

    def initialize_bridge(self) -> None:
        bridge_root = self.bridge_root_override or Path(Utils.user_path("kh3", "bridge"))
        result = self._get_bridge_sync_service().initialize(
            BridgeInitializationInput(
                slot_data=self.slot_data,
                bridge_root=bridge_root,
                seed_name=self.seed_name,
                player_name=self.auth or self.player_names.get(self.slot, "kh3"),
                previous_bridge_dir=self.bridge_dir,
                checked_locations=self.checked_locations,
                locations_checked=self.locations_checked,
                finished_game=self.finished_game,
                bridge_dir_name=self._active_kh3_bridge_dir_name(),
            )
        )
        self.bridge_dir = result.bridge_dir
        self._get_poptracker_sync_service().reset()
        self._kh3_bridge_seed_scope = ItemSyncService.seed_scope(self.slot_data).get("kh3_seed")
        self._get_client_transport_service().clear_payload_cache()
        self.location_key_to_id = result.location_key_to_id
        self.location_id_to_bridge_key = result.location_id_to_bridge_key
        self.locations_checked = result.locations_checked
        self.rebuild_location_display_indexes()
        self.mark_existing_bridge_notifications_processed()
        self.mark_existing_runtime_game_over_processed()

    def _create_bridge_publication_service(self) -> BridgePublicationService:
        return BridgePublicationService(
            BridgeRefreshCallbacks(
                build_items=self.build_items_payload,
                select_items=lambda items, bridge: self._get_item_sync_service().payload_for_refresh(
                    items,
                    bridge_dir=bridge,
                    ap_connected=self._is_ap_connected(),
                    received_items_snapshot_ready=bool(getattr(self, "kh3_received_items_snapshot_ready", False)),
                ),
                build_status=self.build_status_payload,
                success_callback=lambda: (
                    event.set
                    if (event := getattr(self, "integrated_bridge_activity_event", None)) is not None
                    else None
                ),
                publisher=self._get_bridge_publisher,
                profile_scope=PythonProfileScope,
            )
        )

    def write_bridge_files(self) -> asyncio.Future[None] | None:
        if self.bridge_dir is None:
            return None
        return self._create_bridge_publication_service().refresh(
            BridgeRefreshInput(
                bridge_dir=self.bridge_dir,
                slot_data=getattr(self, "slot_data", {}),
                owner_seed=getattr(self, "_kh3_bridge_seed_scope", None),
                room_seed=getattr(self, "seed_name", None),
            )
        )

    def build_status_payload(self, items_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        reported_checks = tuple(sorted(self.checked_locations | self.locations_checked))
        total_locations = self.total_locations or len(self.location_key_to_id)
        received_item_count = self._get_item_sync_service().received_item_count(
            self.items_received,
            bridge_dir=self.bridge_dir,
            ap_connected=self._is_ap_connected(),
            received_items_snapshot_ready=bool(getattr(self, "kh3_received_items_snapshot_ready", False)),
            expected_seed=getattr(self, "slot_data", {}).get("kh3_seed"),
        )
        installed_pak = self._get_seed_policy_service().installed_pak_decision()
        seed_name = self.seed_name or getattr(self, "offline_seed_name", None)
        slot, team = self.slot, self.team
        player_name = self.player_names.get(self.slot, self.auth)
        previous = (
            self._load_bridge_payload("ap_status.json") or {}
            if slot is None and self.bridge_dir is not None and seed_name
            else {}
        )
        return build_bridge_status_payload(
            BridgeStatusInput(
                reported_checks=reported_checks,
                total_locations=total_locations,
                received_item_count=received_item_count,
                seed_name=seed_name,
                slot=slot,
                team=team,
                player_name=player_name,
                previous_status=previous,
                connected=self._is_ap_connected(),
                server_address=self.server_address,
                goal_complete=self.finished_game,
                last_processed_game_state_seq=self.last_processed_game_state_seq,
                installed_pak=installed_pak.status,
                save_seed=self.build_save_seed_status(),
                check_reporting_blocked=bool(
                    getattr(self, "save_seed_mismatch_active", False) or not installed_pak.compatible
                ),
            )
        )

    def _is_ap_connected(self) -> bool:
        return bool(self.server and self.server.socket and not self.server.socket.closed)

    def build_items_payload(self) -> dict[str, Any]:
        source = ItemSyncInput(
            received_items=self.items_received,
            game=self.game,
            player_names=self.player_names,
            location_id_to_bridge_key=getattr(self, "location_id_to_bridge_key", {}),
            slot_data=getattr(self, "slot_data", {}),
            bridge_save_dir=getattr(self, "bridge_save_dir", None),
            lookup_item_name=lambda item_id, game: self.item_names.lookup_in_game(item_id, game),
            lookup_location_name=lambda location_id, slot: self.location_names.lookup_in_slot(location_id, slot),
        )
        return self._get_item_sync_service().cached_items_payload(source)

    def build_slot_location_index(self) -> dict[str, dict[str, Any]]:
        return self._get_item_sync_service().build_slot_location_index(getattr(self, "slot_data", {}))


    async def handle_game_state_file(self) -> None:
        if self.bridge_dir is None or getattr(self, "_bridge_observation_paused", False):
            return
        await self._get_bridge_sync_service().synchronize_game_state(
            GameStateSyncInput(
                bridge_dir=self.bridge_dir,
                location_key_to_id=self.location_key_to_id,
                check_reporting_enabled=bool(getattr(self, "kh3_check_reporting_enabled", False)),
            )
        )

    async def handle_bridge_notifications_file(self) -> None:
        self._get_client_notification_service().handle_bridge_notifications_file()


    async def handle_secret_report_hints(self) -> None:
        await self._get_secret_report_hint_service().publish_pending(
            SecretReportHintCallbacks(
                ready=lambda: self.bridge_dir is not None and self._is_ap_connected(),
                payload=self._load_bridge_sidecar_payload,
                send=self.send_msgs,
            )
        )

    async def handle_bridge_client_command_file(self) -> None:
        plan = self._get_client_command_service().load_bridge_command(
            BridgeCommandInput(
                last_processed_sequence=self.last_processed_client_command_seq,
                ap_connected=bool(self.server and self.server.socket and not self.server.socket.closed),
            )
        )
        await self._apply_bridge_client_command_plan(plan)

    async def _apply_bridge_client_command_plan(self, plan: ClientCommandPlan) -> None:
        await self._create_client_command_executor().apply_bridge_plan(plan)

    def _get_poptracker_sync_service(self) -> PopTrackerSyncService:
        service = getattr(self, "poptracker_sync_service", None)
        if service is None:
            service = PopTrackerSyncService()
            self.poptracker_sync_service = service
        return service

    def _poptracker_route(self) -> TrackerRoute:
        return TrackerRoute(
            team=int(getattr(self, "team", 0) or 0),
            slot=self.slot,
            slot_name=self.player_names.get(self.slot, self.auth),
            seed_name=self.seed_name or getattr(self, "offline_seed_name", None),
        )

    def _poptracker_callbacks(self) -> TrackerCallbacks:
        return TrackerCallbacks(
            ready=lambda: self.bridge_dir is not None and self.slot is not None and self._is_ap_connected(),
            payload=self._load_bridge_sidecar_payload,
            route=self._poptracker_route,
            send=self.send_msgs,
        )

    async def handle_poptracker_runtime_context_bounce(self) -> None:
        await self._get_poptracker_sync_service().publish_map(self._poptracker_callbacks())

    async def handle_poptracker_lucky_emblem_state(self) -> None:
        await self._get_poptracker_sync_service().publish_emblems(self._poptracker_callbacks())


async def bridge_watcher(ctx: KH3Context) -> None:
    objective_source = None
    companion_objectives = False
    dependencies = {
        "game_state": ("game_state.json",),
        "deathlink_game_over": ("runtime_deathlink_state.json", "deathlink_settings.json", "deathlink_network_state.json", "slot_data.json"),
        "poptracker_bounce": ("runtime_status.json",),
        "poptracker_lucky_emblems": ("runtime_lucky_emblem_state.json",),
        "secret_report_hints": ("runtime_secret_report_hints.json",),
        "bridge_notifications": ("bridge_notifications.json",),
        "client_command": ("ap_client_command.json",),
        "mom_challenges": ("runtime_mom_barrier_interaction.json", "game_state.json"),
    }

    def step_signature(name: str):
        nonlocal objective_source, companion_objectives
        root = ctx.bridge_dir
        if root is None:
            return None
        route = (root, ctx.slot, ctx.server, ctx._is_ap_connected(),
                 getattr(ctx, "kh3_check_reporting_enabled", False),
                 getattr(ctx, "_bridge_observation_paused", False), id(ctx.slot_data))
        transport = transport_for(root / "runtime_context.json")
        route += (id(transport), getattr(transport, "connection_generation", None))
        channels = tuple(file_signature(root / channel) for channel in dependencies[name])
        extra = None
        if name == "deathlink_game_over":
            # Heartbeat timestamps do not change the DeathLink binding.
            status = load_optional_json_view(root / "bridge_runtime_status.json") or {}
            extra = status.get("kh3_process_pid")
        elif name == "mom_challenges":
            service = ctx.__dict__.get("_mom_client_service")
            challenge = getattr(service, "_service", None)
            if challenge is not None and any(record["location_id"] not in challenge.state["cleared"]
                                             for record in challenge.state["requests"].values()):
                extra = time.monotonic() // ctx.bridge_poll_interval
        elif name == "game_state":
            if ctx.location_key_to_id is not objective_source:
                objective_source = ctx.location_key_to_id
                companion_objectives = any(key.startswith("KH02:Objective:") for key in objective_source)
            if companion_objectives:
                # The optional KH0.2 companion has its own external file protocol.
                extra = time.monotonic() // 5
        return route, channels, extra

    await watch_bridge(
        BridgePollCallbacks(
            exiting=ctx.exit_event.is_set,
            has_bridge=lambda: ctx.bridge_dir is not None,
            interval=lambda: ctx.bridge_poll_interval,
            publisher=lambda: ctx.__dict__.get("bridge_publisher"),
            recovery=lambda: ctx.__dict__.get("recovery_command_service"),
            set_activity_notify=lambda notify: setattr(ctx, "pipe_activity_notify", notify),
            step_signature=step_signature,
            steps=lambda: (
                ("game_state", ctx.handle_game_state_file),
                ("deathlink_game_over", ctx.handle_runtime_deathlink_game_over),
                ("poptracker_bounce", ctx.handle_poptracker_runtime_context_bounce),
                ("poptracker_lucky_emblems", ctx.handle_poptracker_lucky_emblem_state),
                ("secret_report_hints", ctx.handle_secret_report_hints),
                ("bridge_notifications", ctx.handle_bridge_notifications_file),
                ("client_command", ctx.handle_bridge_client_command_file),
                ("mom_challenges", ctx.handle_mom_challenge_results),
            ),
        ),
        profile_scope=PythonProfileScope,
    )


async def main(
    connect: str | None = None,
    password: str | None = None,
    name: str | None = None,
    bridge_root: str | None = None,
    *,
    integrated_bridge: bool = True,
    kh3_dir: str | None = None,
    save_dir: str | None = None,
    ue4ss_log: str | None = None,
    probe_config: str | None = None,
    kh3_mods_dir: str | None = None,
    bridge_poll_interval: float = 1.0,
) -> None:
    ctx = KH3Context(
        connect,
        password,
        bridge_root,
        integrated_bridge=integrated_bridge,
        kh3_dir=kh3_dir,
        save_dir=save_dir,
        ue4ss_log=ue4ss_log,
        probe_config=probe_config,
        kh3_mods_dir=kh3_mods_dir,
        bridge_poll_interval=bridge_poll_interval,
    )
    if name:
        ctx.auth = name

    offline_startup_safe = await asyncio.to_thread(deactivate_incompatible_seed_paks, ctx.kh3_mods_dir)

    if gui_enabled:
        ctx.lifecycle_service.start_gui()
    else:
        ctx.warn_about_steam_cloud_if_needed()
    ctx.lifecycle_service.start_cli()

    ctx.lifecycle_service.start_bridge_watcher()
    if offline_startup_safe:
        await ctx.initialize_offline_bridge_after_startup()
    if str(connect or "").strip():
        ctx.lifecycle_service.start_server(connect, task_name="ServerLoop")
    else:
        logger.info("KH3 client started disconnected. Press Connect when the room is ready.")

    await ctx.exit_event.wait()
    await ctx.lifecycle_service.shutdown()


def launch(*args: str) -> None:
    import colorama

    colorama.just_fix_windows_console()
    parsed = parse_launch_arguments(args)
    asyncio.run(
        main(
            parsed.connect,
            parsed.password,
            parsed.name,
            parsed.bridge_root,
            integrated_bridge=not parsed.no_integrated_bridge,
            kh3_dir=parsed.kh3_dir,
            save_dir=parsed.save_dir,
            ue4ss_log=parsed.ue4ss_log,
            probe_config=parsed.probe_config,
            kh3_mods_dir=parsed.kh3_mods_dir,
            bridge_poll_interval=parsed.bridge_poll_interval,
        )
    )
