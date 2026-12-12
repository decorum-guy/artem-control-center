import { PageHeader } from "../../ui/PageHeader";
import { useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState, type RefObject, type ReactNode } from "react";
import type { CoffeeDelayedStartRecord, DashboardSnapshot, OverviewLayoutDocument, ServiceSnapshot } from "@artem/contracts";
import type { ShellNavigationTarget } from "../../Shell";
import { useNoticeCenter } from "../../NoticeCenter";
import { DashboardGrid, OverviewWidgetLinks } from "./DashboardGrid";
import { EditToolbar } from "./EditToolbar";
import { WidgetAppearanceSheet } from "./WidgetAppearanceSheet";
import { WidgetPicker } from "./WidgetPicker";
import { overviewEditorEnabled, overviewV2Enabled } from "../../overviewConfig";
import { getOverviewLayout, OverviewLayoutApiError, readBackOverviewLayout, saveOverviewLayout } from "./overviewLayoutApi";
import { overviewFoundationLayout, overviewFixtureModeFromLocation } from "./overviewFixture";
import { overviewEditorDirty, overviewEditorReducer, createOverviewEditorState, makeShippedOverviewDocument, overviewItemsEqual } from "./overviewEditorReducer";
import { projectOverviewLayout, validateOverviewLayout } from "./layoutValidation";
import { useInteractionLock } from "../../InteractionLock";
import { useInterfaceCopy } from "../../interfaceCopy";
import { coffeeEditorPreviewPresentation, type CoffeeEditorPreviewStage } from "../../coffee";
import "./overviewEditor.css";
import { usePortraitViewport } from "../../viewportLayout";
import { useAccess } from "../../AccessControls";
import type { OverviewLayoutProfile } from "./overviewLayoutApi";

function useMeasuredWidth(elementRef: RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(1064);

  useLayoutEffect(() => {
    const element = elementRef.current;
    if (!element) return undefined;

    const update = () => setWidth(Math.max(0, element.clientWidth));
    update();
    if (typeof ResizeObserver !== "undefined") {
      const observer = new ResizeObserver(update);
      observer.observe(element);
      return () => observer.disconnect();
    }
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [elementRef]);

  return width;
}

export function OverviewV2Page({
  snapshot,
  onNavigate,
  onCoffeeAction,
  coffeeActionPending,
  coffeeDelayedStart,
  coffeeDelayedStartPending,
  onCoffeeDelayedStart
}: {
  snapshot: DashboardSnapshot;
  onNavigate: (target: ShellNavigationTarget) => void;
  onCoffeeAction: (service: ServiceSnapshot, actionId: string) => void;
  coffeeActionPending: boolean;
  coffeeDelayedStart: CoffeeDelayedStartRecord | null;
  coffeeDelayedStartPending: boolean;
  onCoffeeDelayedStart: () => void;
}): ReactNode {
  const { copy } = useInterfaceCopy();
  const fixtureMode = overviewFixtureModeFromLocation();
  const { showNotice } = useNoticeCenter();
  const { guardMutation } = useInteractionLock();
  const portrait = usePortraitViewport();
  const { status: accessStatus, available: accessAvailable } = useAccess();
  const requestedProfile: OverviewLayoutProfile = portrait ? "portrait" : "landscape";
  const [profile, setProfile] = useState<OverviewLayoutProfile>(requestedProfile);
  const [editor, dispatch] = useReducer(
    overviewEditorReducer,
    undefined,
    () => createOverviewEditorState(makeShippedOverviewDocument(false))
  );
  const [layoutAvailable, setLayoutAvailable] = useState(false);
  const [layoutLoading, setLayoutLoading] = useState(true);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [appearanceInstanceId, setAppearanceInstanceId] = useState<string | null>(null);
  const [editorPreview, setEditorPreview] = useState<{ instanceId: string; stage: CoffeeEditorPreviewStage } | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [capabilityRevision, setCapabilityRevision] = useState(0);
  // Rotation never discards a draft or changes the destination of a pending save.
  useEffect(() => {
    if (editor.mode === "normal") setProfile(requestedProfile);
  }, [requestedProfile, editor.mode]);
  const etagRef = useRef('"0"');

  useEffect(() => {
    const onCapabilitiesChanged = () => setCapabilityRevision((current) => current + 1);
    window.addEventListener("artem-capabilities-changed", onCapabilitiesChanged);
    return () => window.removeEventListener("artem-capabilities-changed", onCapabilitiesChanged);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLayoutLoading(true);
    void getOverviewLayout(controller.signal, profile)
      .then((result) => {
        if (controller.signal.aborted) return;
        etagRef.current = result.etag;
        setLayoutAvailable(result.available);
        const document: OverviewLayoutDocument = fixtureMode === "default"
          ? result.document
          : { ...result.document, items: overviewFoundationLayout(fixtureMode) as OverviewLayoutDocument["items"] };
        dispatch({ type: "hydrate", document });
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        etagRef.current = '"0"';
        setLayoutAvailable(false);
        dispatch({ type: "hydrate", document: makeShippedOverviewDocument(false) });
      })
      .finally(() => {
        if (!controller.signal.aborted) setLayoutLoading(false);
      });
    return () => controller.abort();
  }, [fixtureMode, capabilityRevision, profile]);

  const editMode = editor.mode !== "normal";
  const saving = editor.mode === "saving";
  const uncertain = editor.mode === "uncertain";
  const dirty = overviewEditorDirty(editor);
  const canWrite = overviewV2Enabled && overviewEditorEnabled && layoutAvailable && editor.canonical.writesEnabled === true && (profile !== "portrait" || accessStatus?.capabilities["overview.layout.edit"]?.allowed === true);
  const canEnterEdit = canWrite && !layoutLoading;
  const visibleItems = editMode ? editor.draft : editor.canonical.items;
  const pageRef = useRef<HTMLDivElement>(null);
  const width = useMeasuredWidth(pageRef);
  const projection = useMemo(() => projectOverviewLayout(visibleItems, width, portrait), [visibleItems, width, portrait]);
  const appearanceItem = appearanceInstanceId
    ? editor.draft.find((item) => item.instanceId === appearanceInstanceId) ?? null
    : null;

  function startEditorPreview(instanceId: string, stage: CoffeeEditorPreviewStage): void {
    setEditorPreview({ instanceId, stage });
    setAppearanceInstanceId(null);
  }

  function closeEditorPreview(): void {
    const current = editorPreview;
    setEditorPreview(null);
    if (current) setAppearanceInstanceId(current.instanceId);
  }

  const runtime = {
    snapshot,
    onNavigate: editMode ? (() => undefined) : onNavigate,
    onCoffeeAction: editMode ? (() => undefined) : onCoffeeAction,
    coffeeActionPending,
    coffeeDelayedStart,
    coffeeDelayedStartPending,
    onCoffeeDelayedStart,
    editMode,
    editorPreview
  };

  useEffect(() => {
    if (!editorPreview) return undefined;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setEditorPreview(null);
      setAppearanceInstanceId(editorPreview.instanceId);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [editorPreview]);

  useEffect(() => {
    if (layoutLoading || editMode) return;
    if (profile === "portrait" && !accessStatus && accessAvailable) return;
    const query = new URLSearchParams(window.location.search);
    if (query.get("overviewEdit") !== "1") return;

    query.delete("overviewEdit");
    const nextSearch = query.toString();
    window.history.replaceState({}, "", `/overview${nextSearch ? `?${nextSearch}` : ""}`);

    if (canEnterEdit) {
      dispatch({ type: "enter" });
      return;
    }

    const detail = !overviewV2Enabled || !overviewEditorEnabled
      ? "Настройка обзора недоступна в этой версии."
      : !layoutAvailable
        ? "Не удалось загрузить настройки обзора. Попробуйте позже."
        : "Изменение обзора сейчас отключено.";
    showNotice({
      id: "overview.layout.configure",
      severity: "warning",
      title: "Настройка обзора недоступна",
      detail,
      timeoutMs: 8_000
    });
  }, [canEnterEdit, editMode, layoutAvailable, layoutLoading, showNotice, profile, accessStatus, accessAvailable]);

  async function reconcileUncertain(candidate: OverviewLayoutDocument["items"]): Promise<void> {
    try {
      const read = await readBackOverviewLayout(undefined, profile);
      if (!read.available) {
        dispatch({ type: "save-uncertain", message: "Не удалось проверить сохранение. Изменения остаются на экране; повторно сохранять их не нужно." });
        return;
      }
      etagRef.current = read.etag;
      if (overviewItemsEqual(read.document.items, candidate)) {
        dispatch({ type: "save-succeeded", document: read.document });
        setAppearanceInstanceId(null);
        setEditorPreview(null);
        showNotice({ id: "overview.layout.save", severity: "success", title: "Панель сохранена", detail: "Изменения применены.", timeoutMs: 6_000 });
        return;
      }
      dispatch({ type: "save-conflict", message: "Панель изменилась в другом окне. Ваши изменения пока не сохранены." });
      showNotice({
        id: "overview.layout.conflict",
        severity: "warning",
        title: "Панель изменилась",
        detail: "Загрузите текущую версию панели перед продолжением.",
        timeoutMs: 10_000
      });
    } catch {
      dispatch({ type: "save-uncertain", message: "Не удалось проверить результат. Изменения остаются на экране; повторно сохранять их не нужно." });
    }
  }

  async function saveDraft(): Promise<void> {
    if (!guardMutation()) {
      const message = "Панель заблокирована. Удерживайте замок для разблокировки.";
      dispatch({ type: "message", message });
      setAnnouncement(message);
      return;
    }
    const validation = validateOverviewLayout(editor.draft);
    if (!validation.valid) {
      const message = "Некоторые виджеты размещены или настроены некорректно. Исправьте их перед сохранением.";
      dispatch({ type: "message", message });
      setAnnouncement(message);
      return;
    }
    const candidate = editor.draft.map((item) => ({ ...item, placement: { ...item.placement }, config: item.config ? { ...item.config } : {} }));
    dispatch({ type: "save-started" });
    try {
      if (!guardMutation()) {
        const message = "Панель заблокирована. Удерживайте замок для разблокировки.";
        dispatch({ type: "save-failed", message });
        setAnnouncement(message);
        return;
      }
      const result = await saveOverviewLayout(candidate, etagRef.current, undefined, profile);
      etagRef.current = result.etag;
      dispatch({ type: "save-succeeded", document: result.document });
      setAppearanceInstanceId(null);
      setEditorPreview(null);
      showNotice({ id: "overview.layout.save", severity: "success", title: "Панель сохранена", detail: "Изменения применены.", timeoutMs: 6_000 });
    } catch (error) {
      if (error instanceof OverviewLayoutApiError && error.conflict) {
        dispatch({ type: "save-conflict", message: "Панель изменилась в другом окне. Ваши изменения остаются на экране." });
        showNotice({
          id: "overview.layout.conflict",
          severity: "warning",
          title: "Панель изменилась в другом окне",
          detail: "Загрузите текущую версию, чтобы продолжить.",
          timeoutMs: 10_000
        });
        return;
      }
      if (error instanceof OverviewLayoutApiError && error.uncertain) {
        dispatch({ type: "save-uncertain", message: "Не удалось сразу подтвердить сохранение. Проверяем ещё раз…" });
        void reconcileUncertain(candidate);
        return;
      }
      const message = error instanceof Error ? error.message : "Сохранение не выполнено.";
      dispatch({ type: "save-failed", message });
      setAnnouncement(message);
    }
  }

  async function loadCurrentServer(): Promise<void> {
    try {
      const result = await getOverviewLayout(undefined, profile);
      if (!result.available) {
        dispatch({ type: "message", message: "Текущая версия панели пока недоступна." });
        return;
      }
      etagRef.current = result.etag;
      dispatch({ type: "load-server", document: result.document });
      setAppearanceInstanceId(null);
      setEditorPreview(null);
    } catch {
      dispatch({ type: "message", message: "Не удалось загрузить текущую версию панели." });
    }
  }

  function cancelEdit(): void {
    dispatch({ type: "cancel" });
    setPickerOpen(false);
    setAppearanceInstanceId(null);
    setEditorPreview(null);
    setAnnouncement("");
  }

  const toolbar = editMode && editorPreview ? (
    <header className="overview-v2-toolbar overview-v2-toolbar--edit overview-v2-toolbar--preview" data-testid="overview-editor-preview-toolbar">
      <p className="overview-v2-preview-label" role="status" aria-live="polite">
        Предпросмотр: {coffeeEditorPreviewPresentation(editorPreview.stage).label}
      </p>
      <button
        type="button"
        className="overview-v2-toolbar__secondary"
        data-testid="overview-editor-preview-close"
        onClick={closeEditorPreview}
      >
        Закрыть предпросмотр
      </button>
    </header>
  ) : editMode ? (
    <EditToolbar
      dirty={dirty}
      saving={saving}
      uncertain={uncertain}
      canWrite={canWrite}
      message={editor.message}
      conflict={editor.conflict}
      onAdd={() => setPickerOpen(true)}
      onReset={() => {
        dispatch({ type: "reset" });
        setAppearanceInstanceId(null);
        setEditorPreview(null);
      }}
      onCancel={cancelEdit}
      onSave={() => void saveDraft()}
      onReconcile={() => void reconcileUncertain(editor.draft)}
      onLoadCurrent={() => void loadCurrentServer()}
    />
  ) : (
    <PageHeader composition="header" className="overview-v2-toolbar" data-testid="overview-toolbar">
      <div className="overview-v2-toolbar__copy">
        <h1>{copy("page.overview.title")}</h1>
        {copy("page.overview.subtitle") && <p>{copy("page.overview.subtitle")}</p>}
      </div>
      {!layoutLoading && profile === requestedProfile && <OverviewWidgetLinks projection={projection} width={width} />}
    </PageHeader>
  );

  return (
    <div ref={pageRef} className={`overview-v2-page${editMode ? " overview-v2-page--editing" : ""}`} data-testid="route-overview-v2" data-snapshot-mode={snapshot.mode} data-editor-mode={editor.mode} data-layout-profile={profile}>
      {toolbar}
      {editMode && (portrait || profile === "portrait") && <p className="overview-profile-label" role="status">{profile === "portrait" ? "Портретная раскладка" : "Альбомная раскладка"}{profile !== requestedProfile ? " · Завершите редактирование этой раскладки перед переключением" : ""}</p>}
      {announcement && <p className="overview-edit-announcement" aria-live="polite">{announcement}</p>}
      {editor.canonical.warnings && editor.canonical.warnings.length > 0 && !editMode && (
        <p className="overview-v2-layout-warning" data-testid="overview-layout-warning">Показана восстановленная версия панели.</p>
      )}
      {editMode && editor.canonical.unplaced && editor.canonical.unplaced.length > 0 && (
        <section className="overview-unplaced" data-testid="overview-unplaced">
          <h2>Неразмещённые</h2>
          {editor.canonical.unplaced.map((record) => (
            <p key={`${record.instanceId}-${record.widgetType}`}><strong>{record.instanceId}</strong> · {record.widgetType} — {record.reason}</p>
          ))}
        </section>
      )}
      <DashboardGrid
        projection={projection}
        runtime={runtime}
        editMode={editMode}
        selectedInstanceId={editor.selectedInstanceId}
        chromeHiddenInstanceId={editorPreview?.instanceId ?? appearanceInstanceId}
        editingDisabled={saving || uncertain}
        onSelect={(instanceId) => dispatch({ type: "select", instanceId })}
        onMove={(instanceId, dx, dy) => {
          if (portrait) dispatch({ type: "reorder", instanceId, direction: Math.sign(dy || dx) });
          else dispatch({ type: "move", instanceId, dx, dy });
          setAnnouncement("");
        }}
        onResize={(instanceId, sizeVariant) => {
          dispatch({ type: "resize", instanceId, sizeVariant });
          setAnnouncement("");
        }}
        onRemove={(instanceId) => {
          dispatch({ type: "remove", instanceId });
          setAppearanceInstanceId(null);
          setEditorPreview(null);
        }}
        onOpenAppearance={(instanceId) => {
          dispatch({ type: "select", instanceId });
          setAppearanceInstanceId(instanceId);
        }}
        onAnnounce={setAnnouncement}
      />
      {pickerOpen && editMode && (
        <WidgetPicker
          items={editor.draft}
          onAdd={(widgetType) => dispatch({ type: "add", widgetType })}
          onClose={() => setPickerOpen(false)}
        />
      )}
      {appearanceItem && editMode && (
        <WidgetAppearanceSheet
          item={appearanceItem}
          onChange={(key, value) => dispatch({ type: "set-config", instanceId: appearanceItem.instanceId, key, value })}
          onReset={() => dispatch({ type: "reset-widget-config", instanceId: appearanceItem.instanceId })}
          onPreview={(stage) => startEditorPreview(appearanceItem.instanceId, stage)}
          onClose={() => setAppearanceInstanceId(null)}
        />
      )}
    </div>
  );
}
