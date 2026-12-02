"use client";

import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export interface AgentMeta {
  step: number;
  id: string;
  name: string;
  stage: string;
  uses_llm: boolean;
  role: string;
  output: string;
  file: string;
}

export interface AgentRuntimeState {
  status: "idle" | "working" | "done" | "error" | "paused";
  lastMessage: string;
  eventCount: number;
  avgLatencyMs: number;
}

export interface FloatingCallout {
  agentId: string;
  agentLabel: string;
  text: string;
  actionLabel: string;
  onAction: () => void;
}

interface Props {
  agents: AgentMeta[];
  runtimeByAgent: Record<string, AgentRuntimeState>;
  activeAgentId: string | null;
  flowSourceId?: string | null;
  flowTargetId?: string | null;
  selectedAgentId: string | null;
  onSelectAgent: (agentId: string) => void;
  ragStats: { docs: number; chunks: number };
  brainStats: { coverage: number; evidence: number; iteration: number };
  pipelineStats: { total: number; running: number; completed: number; failed: number };
  callouts: FloatingCallout[];
  isReplaying?: boolean;
  onToggleReplay?: () => void;
  replayCaption?: string;
}

interface DeskLayout {
  id: string;
  shortLabel: string;
  pos: [number, number, number];
  rotY: number;
  shirtColor: number;
  hairColor: number;
  zoneColor: number;
  labelY: number;
}

const DESK_LAYOUTS: DeskLayout[] = [
  // Zone 1: Intake & Plan (Blue)
  { id: "goal_understanding", shortLabel: "Goal Agent", pos: [-8.0, 0, -4.2], rotY: 0, shirtColor: 0x1d4ed8, hairColor: 0x3b2f2f, zoneColor: 0x2563eb, labelY: 1.9 },
  { id: "planning", shortLabel: "Planner", pos: [-4.0, 0, -4.6], rotY: 0, shirtColor: 0x2563eb, hairColor: 0x1f2937, zoneColor: 0x2563eb, labelY: 1.9 },

  // Zone 2: Research & Tools (Orange)
  { id: "tool_selection", shortLabel: "Tool Router", pos: [-5.6, 0, 0.2], rotY: 0, shirtColor: 0xea580c, hairColor: 0x451a03, zoneColor: 0xea580c, labelY: 1.9 },
  { id: "action_execution", shortLabel: "Action Runner", pos: [-1.7, 0, 0.7], rotY: 0, shirtColor: 0xf97316, hairColor: 0x1f2937, zoneColor: 0xea580c, labelY: 1.9 },
  { id: "observation_processing", shortLabel: "Observer", pos: [2.1, 0, 0.2], rotY: 0, shirtColor: 0xd97706, hairColor: 0x3f2e21, zoneColor: 0xea580c, labelY: 1.9 },

  // Zone 3 & 4: Reflect, Verify & Report (Emerald)
  { id: "evaluation_reflection", shortLabel: "Evaluator", pos: [-1.2, 0, 5.2], rotY: 0, shirtColor: 0x059669, hairColor: 0x1f2937, zoneColor: 0x10b981, labelY: 1.9 },
  { id: "human_approval_gate", shortLabel: "HITL Gate", pos: [2.7, 0, 5.2], rotY: 0, shirtColor: 0xd97706, hairColor: 0x451a03, zoneColor: 0x10b981, labelY: 1.9 },
  { id: "citation_verifier", shortLabel: "Verifier", pos: [6.8, 0, 1.3], rotY: 0, shirtColor: 0x059669, hairColor: 0x292524, zoneColor: 0x10b981, labelY: 1.9 },
  { id: "final_report", shortLabel: "Report Writer", pos: [7.0, 0, 5.1], rotY: 0, shirtColor: 0x0f766e, hairColor: 0x1f2937, zoneColor: 0x10b981, labelY: 1.9 },

  // Command Director Desk (Top-Right Charcoal/Indigo)
  { id: "decision_engine", shortLabel: "Director", pos: [7.0, 0, -4.3], rotY: -Math.PI / 8, shirtColor: 0x1e293b, hairColor: 0x111827, zoneColor: 0x4f46e5, labelY: 2.0 },
];

const BRAIN_POS: [number, number, number] = [3.1, 0, -3.5];
const VAULT_POS: [number, number, number] = [-9.2, 0, 3.8];
const KIOSK_POS: [number, number, number] = [9.5, 0, 5.4];

const FLOW_TRACKS: Array<[string, string, number]> = [
  ["goal_understanding", "planning", 0x3b82f6],
  ["planning", "tool_selection", 0x6366f1],
  ["tool_selection", "action_execution", 0xf97316],
  ["action_execution", "observation_processing", 0xf97316],
  ["observation_processing", "evaluation_reflection", 0x10b981],
  ["evaluation_reflection", "decision_engine", 0x4f46e5],
  ["decision_engine", "citation_verifier", 0x10b981],
  ["citation_verifier", "final_report", 0x0f766e],
];

function createFloorLabelMesh(text: string, colorHex: string, width = 5.4): THREE.Mesh {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 84;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = "700 30px Inter, system-ui, sans-serif";
    ctx.fillStyle = colorHex;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 10, 42);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(width, width * (84 / 512)),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
  );
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
}

function createFunnelBoardTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 220;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#0F172A";
  ctx.fillRect(0, 0, 512, 220);
  ctx.fillStyle = "#94A3B8";
  ctx.font = "700 20px Inter, system-ui, sans-serif";
  ctx.fillText("AGENTIC FUNNEL", 24, 34);
  const bars = [
    { label: "Goal", w: 410, col: "#3B82F6" },
    { label: "Plan", w: 360, col: "#6366F1" },
    { label: "Search", w: 300, col: "#F97316" },
    { label: "Eval", w: 245, col: "#10B981" },
    { label: "Verify", w: 205, col: "#22C55E" },
  ];
  bars.forEach((b, i) => {
    const y = 56 + i * 31;
    ctx.fillStyle = "#CBD5E1";
    ctx.font = "600 15px Inter, system-ui, sans-serif";
    ctx.fillText(b.label, 24, y + 14);
    ctx.fillStyle = b.col;
    ctx.fillRect(90, y, b.w, 20);
  });
  return new THREE.CanvasTexture(canvas);
}

function createKanbanBoardTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 240;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, 512, 240);
  ctx.strokeStyle = "#CBD5E1";
  ctx.lineWidth = 6;
  ctx.strokeRect(4, 4, 504, 232);
  const cols = [
    { title: "GOAL", bg: "#DBEAFE", accent: "#2563EB" },
    { title: "PLAN", bg: "#E0E7FF", accent: "#4F46E5" },
    { title: "TOOLS", bg: "#FFEDD5", accent: "#EA580C" },
    { title: "VERIFIED", bg: "#D1FAE5", accent: "#059669" },
  ];
  cols.forEach((c, idx) => {
    const x = 18 + idx * 121;
    ctx.fillStyle = c.bg;
    ctx.fillRect(x, 18, 110, 204);
    ctx.fillStyle = "#1E293B";
    ctx.font = "700 15px Inter, system-ui, sans-serif";
    ctx.fillText(c.title, x + 12, 42);
    for (let r = 0; r < 4; r++) {
      ctx.fillStyle = r === 0 ? c.accent : "#94A3B8";
      ctx.fillRect(x + 12, 62 + r * 36, 86, 18);
    }
  });
  return new THREE.CanvasTexture(canvas);
}

function createPipelineBoardTexture(stats: { total: number; running: number; completed: number; failed: number }): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 640;
  canvas.height = 200;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#0F172A";
  ctx.fillRect(0, 0, 640, 200);
  ctx.fillStyle = "#94A3B8";
  ctx.font = "700 22px Inter, system-ui, sans-serif";
  ctx.fillText("PIPELINE TODAY", 28, 42);

  ctx.fillStyle = "#22C55E";
  ctx.beginPath();
  ctx.arc(570, 34, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#86EFAC";
  ctx.font = "700 18px Inter, system-ui, sans-serif";
  ctx.fillText("LIVE", 585, 40);

  const items = [
    { label: "TOTAL", val: String(stats.total), col: "#FFFFFF" },
    { label: "RUNNING", val: String(stats.running), col: "#38BDF8" },
    { label: "COMPLETED", val: String(stats.completed), col: "#34D399" },
    { label: "FAILED", val: String(stats.failed), col: "#FB7185" },
  ];
  items.forEach((it, idx) => {
    const x = 28 + idx * 152;
    ctx.fillStyle = "#94A3B8";
    ctx.font = "600 16px Inter, system-ui, sans-serif";
    ctx.fillText(it.label, x, 92);
    ctx.fillStyle = it.col;
    ctx.font = "800 52px Inter, system-ui, sans-serif";
    ctx.fillText(it.val, x, 152);
    ctx.fillStyle = idx === 2 ? "#10B981" : "#F97316";
    ctx.fillRect(x, 168, 96, 5);
  });
  return new THREE.CanvasTexture(canvas);
}

function createScreenTexture(accent: string): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 80;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#0F172A";
  ctx.fillRect(0, 0, 128, 80);
  ctx.fillStyle = accent;
  ctx.fillRect(10, 14, 52, 8);
  ctx.fillStyle = "#334155";
  ctx.fillRect(10, 30, 96, 6);
  ctx.fillRect(10, 42, 74, 6);
  ctx.fillStyle = "#22C55E";
  ctx.fillRect(10, 56, 42, 10);
  return new THREE.CanvasTexture(canvas);
}

function createKioskTexture(completedCount: number): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#111827";
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = "#86EFAC";
  ctx.font = "700 22px Inter, system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("REPORTS READY", 128, 56);
  ctx.fillStyle = "#FFFFFF";
  ctx.font = "800 108px Inter, system-ui, sans-serif";
  ctx.fillText(String(completedCount), 128, 168);
  ctx.fillStyle = "#10B981";
  ctx.fillRect(48, 200, 160, 12);
  return new THREE.CanvasTexture(canvas);
}

export default function AgentCommandCenter3D({
  runtimeByAgent,
  activeAgentId,
  flowSourceId,
  flowTargetId,
  selectedAgentId,
  onSelectAgent,
  ragStats,
  brainStats,
  pipelineStats,
  callouts,
  isReplaying = false,
  onToggleReplay,
  replayCaption,
}: Props) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.OrthographicCamera | null>(null);
  const pipelineBoardMatRef = useRef<THREE.MeshBasicMaterial | null>(null);
  const kioskMatRef = useRef<THREE.MeshBasicMaterial | null>(null);

  const [labelCoords, setLabelCoords] = useState<Record<string, { x: number; y: number }>>({});
  const [containerSize, setContainerSize] = useState({ w: 960, h: 560 });

  const activeRef = useRef(activeAgentId);
  const flowSourceRef = useRef(flowSourceId);
  const flowTargetRef = useRef(flowTargetId);
  const selectedRef = useRef(selectedAgentId);
  const runtimeRef = useRef(runtimeByAgent);
  const onSelectRef = useRef(onSelectAgent);

  activeRef.current = activeAgentId;
  flowSourceRef.current = flowSourceId;
  flowTargetRef.current = flowTargetId;
  selectedRef.current = selectedAgentId;
  runtimeRef.current = runtimeByAgent;
  onSelectRef.current = onSelectAgent;

  // Update 3D wallboard & kiosk textures dynamically when stats change
  useEffect(() => {
    if (pipelineBoardMatRef.current) {
      const nextTex = createPipelineBoardTexture(pipelineStats);
      pipelineBoardMatRef.current.map?.dispose();
      pipelineBoardMatRef.current.map = nextTex;
      pipelineBoardMatRef.current.needsUpdate = true;
    }
    if (kioskMatRef.current) {
      const nextKiosk = createKioskTexture(pipelineStats.completed);
      kioskMatRef.current.map?.dispose();
      kioskMatRef.current.map = nextKiosk;
      kioskMatRef.current.needsUpdate = true;
    }
  }, [pipelineStats]);

  const resetCamera = () => {
    const cam = cameraRef.current;
    const ctrl = controlsRef.current;
    if (!cam || !ctrl) return;
    ctrl.target.set(0.2, 0.2, 0.4);
    cam.position.set(16.5, 14.5, 16.5);
    cam.zoom = 1.08;
    cam.updateProjectionMatrix();
    ctrl.update();
  };

  const adjustZoom = (delta: number) => {
    const cam = cameraRef.current;
    if (!cam) return;
    cam.zoom = Math.max(0.65, Math.min(2.4, +(cam.zoom + delta).toFixed(2)));
    cam.updateProjectionMatrix();
  };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf4edf6);

    const width = container.clientWidth || 960;
    const height = container.clientHeight || 560;
    setContainerSize({ w: width, h: height });

    const aspect = width / height;
    const frustumSize = 14.2;

    const camera = new THREE.OrthographicCamera(
      (-frustumSize * aspect) / 2,
      (frustumSize * aspect) / 2,
      frustumSize / 2,
      -frustumSize / 2,
      0.1,
      120
    );
    camera.position.set(16.5, 14.5, 16.5);
    camera.zoom = 1.08;
    camera.updateProjectionMatrix();
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "default" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0.2, 0.2, 0.4);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enableRotate = true;
    controls.enablePan = true;
    controls.enableZoom = true;
    controls.minZoom = 0.65;
    controls.maxZoom = 2.4;
    controls.minPolarAngle = 0.35;
    controls.maxPolarAngle = Math.PI / 2.25;
    controls.screenSpacePanning = true;
    controls.update();
    controlsRef.current = controls;

    // Warm studio lighting matching reference screenshots
    const hemiLight = new THREE.HemisphereLight(0xfff9fc, 0xe4d9ea, 1.42);
    scene.add(hemiLight);

    const dirLight = new THREE.DirectionalLight(0xfffdfb, 1.12);
    dirLight.position.set(14, 24, 12);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    dirLight.shadow.camera.near = 2;
    dirLight.shadow.camera.far = 55;
    const d = 15;
    dirLight.shadow.camera.left = -d;
    dirLight.shadow.camera.right = d;
    dirLight.shadow.camera.top = d;
    dirLight.shadow.camera.bottom = -d;
    scene.add(dirLight);

    // Warm Blush-Lavender Floor Slab
    const floor = new THREE.Mesh(
      new THREE.BoxGeometry(24, 0.45, 16.5),
      new THREE.MeshStandardMaterial({ color: 0xf7f0f8, roughness: 0.92 })
    );
    floor.position.set(0, -0.225, 0.6);
    floor.receiveShadow = true;
    scene.add(floor);

    const grid = new THREE.GridHelper(24, 24, 0xe5d9ea, 0xefe7f3);
    grid.position.set(0, 0.01, 0.6);
    scene.add(grid);

    // Warm Back L-Shaped Office Walls
    const wallMat = new THREE.MeshStandardMaterial({ color: 0xf2e9f4, roughness: 0.88 });
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(24, 5.2, 0.28), wallMat);
    backWall.position.set(0, 2.6, -7.5);
    backWall.receiveShadow = true;
    scene.add(backWall);

    const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.28, 5.2, 16.5), wallMat);
    leftWall.position.set(-12, 2.6, 0.6);
    leftWall.receiveShadow = true;
    scene.add(leftWall);

    // Crisp 3D Wallboards Rendered Directly on Wall Surfaces
    const funnelBoard = new THREE.Mesh(
      new THREE.PlaneGeometry(5.4, 2.3),
      new THREE.MeshBasicMaterial({ map: createFunnelBoardTexture() })
    );
    funnelBoard.rotation.y = Math.PI / 2;
    funnelBoard.position.set(-11.82, 2.85, -3.5);
    scene.add(funnelBoard);

    const kanbanBoard = new THREE.Mesh(
      new THREE.PlaneGeometry(4.8, 2.2),
      new THREE.MeshBasicMaterial({ map: createKanbanBoardTexture() })
    );
    kanbanBoard.position.set(-1.6, 3.0, -7.32);
    scene.add(kanbanBoard);

    const pBoardMat = new THREE.MeshBasicMaterial({ map: createPipelineBoardTexture(pipelineStats) });
    pipelineBoardMatRef.current = pBoardMat;
    const pipelineBoard = new THREE.Mesh(new THREE.PlaneGeometry(6.2, 1.95), pBoardMat);
    pipelineBoard.position.set(6.4, 2.9, -7.32);
    scene.add(pipelineBoard);

    // Minimalist Wall Clock above Shared Brain
    const clockFace = new THREE.Mesh(
      new THREE.CircleGeometry(0.55, 24),
      new THREE.MeshBasicMaterial({ color: 0xffffff })
    );
    clockFace.position.set(2.8, 3.4, -7.33);
    scene.add(clockFace);
    const clockRim = new THREE.Mesh(
      new THREE.RingGeometry(0.52, 0.57, 24),
      new THREE.MeshBasicMaterial({ color: 0x334155 })
    );
    clockRim.position.set(2.8, 3.4, -7.32);
    scene.add(clockRim);

    // Zone Floor Mats with Warm Pastel Tints & Floor Typography
    function addZoneMat(x: number, z: number, w: number, depth: number, fill: number, border: number, title: string, titleColor: string) {
      const matMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(w, depth),
        new THREE.MeshBasicMaterial({ color: fill, transparent: true, opacity: 0.92 })
      );
      matMesh.rotation.x = -Math.PI / 2;
      matMesh.position.set(x, 0.018, z);
      scene.add(matMesh);

      const edges = new THREE.EdgesGeometry(new THREE.BoxGeometry(w, 0.01, depth));
      const line = new THREE.LineSegments(
        edges,
        new THREE.LineBasicMaterial({ color: border, transparent: true, opacity: 0.55 })
      );
      line.position.set(x, 0.022, z);
      scene.add(line);

      const label = createFloorLabelMesh(title, titleColor, 5.4);
      label.position.set(x - w / 2 + 2.85, 0.028, z + depth / 2 - 0.36);
      scene.add(label);
    }

    addZoneMat(-6.0, -4.4, 8.6, 3.8, 0xe8eeff, 0x3b82f6, "INTAKE & PLAN", "#1D4ED8");
    addZoneMat(-1.7, 0.4, 12.2, 3.8, 0xfdece6, 0xf97316, "RESEARCH & TOOLS", "#C2410C");
    addZoneMat(3.2, 5.1, 12.4, 3.8, 0xe6f6ee, 0x10b981, "REFLECT · VERIFY · REPORT", "#047857");
    addZoneMat(7.0, -4.3, 5.4, 3.8, 0xefecf8, 0x4f46e5, "COMMAND", "#3730A3");

    // Plants
    function addPlant(x: number, z: number) {
      const grp = new THREE.Group();
      const pot = new THREE.Mesh(
        new THREE.CylinderGeometry(0.22, 0.16, 0.36, 12),
        new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.6 })
      );
      pot.position.y = 0.18;
      pot.castShadow = true;
      grp.add(pot);

      const leafMat = new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.6 });
      for (let i = 0; i < 4; i++) {
        const leaf = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.55, 6), leafMat);
        leaf.position.set(Math.cos((i * Math.PI) / 2) * 0.08, 0.52, Math.sin((i * Math.PI) / 2) * 0.08);
        leaf.rotation.z = (i % 2 === 0 ? 1 : -1) * 0.25;
        leaf.castShadow = true;
        grp.add(leaf);
      }
      grp.position.set(x, 0, z);
      scene.add(grp);
    }
    addPlant(-10.8, -6.5);
    addPlant(0.8, -6.5);
    addPlant(10.8, -6.5);
    addPlant(-10.8, 7.2);

    // 3D RAG Vault (Blue Stacked Database Cylinder)
    const vaultGroup = new THREE.Group();
    vaultGroup.position.set(...VAULT_POS);
    const vaultBodyMat = new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.32, metalness: 0.28 });
    const vaultRingMat = new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      emissive: 0x0284c7,
      emissiveIntensity: 0.65,
    });
    for (let i = 0; i < 3; i++) {
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.75, 0.75, 0.38, 24), vaultBodyMat);
      cyl.position.y = 0.22 + i * 0.46;
      cyl.castShadow = true;
      vaultGroup.add(cyl);

      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.76, 0.035, 10, 28), vaultRingMat);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = 0.4 + i * 0.46;
      vaultGroup.add(ring);
    }
    scene.add(vaultGroup);

    // 3D Reports Ready Pedestal Kiosk (matching "43 Meetings Booked" kiosk in screenshot 1)
    const kioskGroup = new THREE.Group();
    kioskGroup.position.set(...KIOSK_POS);
    const kioskBase = new THREE.Mesh(
      new THREE.BoxGeometry(1.15, 1.45, 1.15),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.45 })
    );
    kioskBase.position.y = 0.725;
    kioskBase.castShadow = true;
    kioskGroup.add(kioskBase);

    const kMat = new THREE.MeshBasicMaterial({ map: createKioskTexture(pipelineStats.completed) });
    kioskMatRef.current = kMat;
    const kioskFace = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.95), kMat);
    kioskFace.position.set(0, 0.8, 0.585);
    kioskGroup.add(kioskFace);
    const kioskFaceRight = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.95), kMat);
    kioskFaceRight.rotation.y = Math.PI / 2;
    kioskFaceRight.position.set(0.585, 0.8, 0);
    kioskGroup.add(kioskFaceRight);
    scene.add(kioskGroup);

    // 3D Shared Brain Pedestal + Neural Sphere
    const brainGroup = new THREE.Group();
    brainGroup.position.set(...BRAIN_POS);
    const pedestalMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.38 });
    const ped1 = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 1.05, 0.3, 28), pedestalMat);
    ped1.position.y = 0.15;
    ped1.receiveShadow = true;
    ped1.castShadow = true;
    brainGroup.add(ped1);

    const ped2 = new THREE.Mesh(new THREE.CylinderGeometry(0.65, 0.72, 0.35, 28), pedestalMat);
    ped2.position.y = 0.45;
    ped2.castShadow = true;
    brainGroup.add(ped2);

    const floorRing = new THREE.Mesh(
      new THREE.RingGeometry(1.15, 1.28, 36),
      new THREE.MeshBasicMaterial({ color: 0xf59e0b, side: THREE.DoubleSide, transparent: true, opacity: 0.8 })
    );
    floorRing.rotation.x = -Math.PI / 2;
    floorRing.position.y = 0.03;
    brainGroup.add(floorRing);

    const brainCore = new THREE.Group();
    brainCore.position.y = 1.35;
    const wireSphere = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.58, 1),
      new THREE.MeshBasicMaterial({ color: 0x3b82f6, wireframe: true, transparent: true, opacity: 0.7 })
    );
    brainCore.add(wireSphere);

    const nodeGeo = new THREE.SphereGeometry(0.068, 10, 10);
    const blueNodeMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, emissive: 0x1d4ed8, emissiveIntensity: 0.55 });
    const orangeNodeMat = new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xea580c, emissiveIntensity: 0.55 });
    const posAttr = wireSphere.geometry.attributes.position;
    for (let i = 0; i < Math.min(posAttr.count, 24); i++) {
      const node = new THREE.Mesh(nodeGeo, i % 3 === 0 ? orangeNodeMat : blueNodeMat);
      node.position.set(posAttr.getX(i), posAttr.getY(i), posAttr.getZ(i));
      brainCore.add(node);
    }
    brainGroup.add(brainCore);
    scene.add(brainGroup);

    // 10 Interactive Agent Desks with Textured Monitor Screens
    const clickableMeshes: THREE.Object3D[] = [];
    const deskObjects: Record<
      string,
      {
        group: THREE.Group;
        ring: THREE.Mesh;
        head: THREE.Mesh;
        labelWorldPos: THREE.Vector3;
      }
    > = {};

    const woodMat = new THREE.MeshStandardMaterial({ color: 0xe6cdb9, roughness: 0.72 });
    const legMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5 });
    const monitorFrameMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4 });
    const chairMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xd99b78, roughness: 0.65 });
    const scrBlueTex = createScreenTexture("#38BDF8");
    const scrGreenTex = createScreenTexture("#34D399");

    for (const cfg of DESK_LAYOUTS) {
      const g = new THREE.Group();
      g.position.set(...cfg.pos);
      g.rotation.y = cfg.rotY;
      g.userData = { agentId: cfg.id };

      const ring = new THREE.Mesh(
        new THREE.RingGeometry(1.05, 1.24, 32),
        new THREE.MeshBasicMaterial({ color: cfg.zoneColor, side: THREE.DoubleSide, transparent: true, opacity: 0.0 })
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.03;
      g.add(ring);

      const deskTop = new THREE.Mesh(new THREE.BoxGeometry(1.85, 0.1, 0.9), woodMat);
      deskTop.position.set(0, 0.72, -0.25);
      deskTop.castShadow = true;
      deskTop.receiveShadow = true;
      deskTop.userData = { agentId: cfg.id };
      g.add(deskTop);
      clickableMeshes.push(deskTop);

      for (const lx of [-0.82, 0.82]) {
        for (const lz of [-0.62, 0.12]) {
          const leg = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.7, 0.07), legMat);
          leg.position.set(lx, 0.35, lz);
          leg.castShadow = true;
          g.add(leg);
        }
      }

      for (const [idx, mx] of [-0.42, 0.42].entries()) {
        const mon = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.44, 0.05), monitorFrameMat);
        mon.position.set(mx, 1.05, -0.45);
        mon.rotation.y = idx === 0 ? 0.12 : -0.12;
        mon.castShadow = true;
        mon.userData = { agentId: cfg.id };
        g.add(mon);
        clickableMeshes.push(mon);

        const scr = new THREE.Mesh(
          new THREE.PlaneGeometry(0.62, 0.36),
          new THREE.MeshBasicMaterial({ map: idx === 0 ? scrBlueTex : scrGreenTex })
        );
        scr.position.set(mx, 1.05, -0.422);
        scr.rotation.y = idx === 0 ? 0.12 : -0.12;
        g.add(scr);
      }

      const seat = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.1, 0.55), chairMat);
      seat.position.set(0, 0.45, 0.55);
      seat.castShadow = true;
      g.add(seat);

      const back = new THREE.Mesh(new THREE.BoxGeometry(0.52, 0.62, 0.08), chairMat);
      back.position.set(0, 0.78, 0.8);
      back.castShadow = true;
      g.add(back);

      const torso = new THREE.Mesh(
        new THREE.CylinderGeometry(0.2, 0.25, 0.52, 12),
        new THREE.MeshStandardMaterial({ color: cfg.shirtColor, roughness: 0.6 })
      );
      torso.position.set(0, 0.74, 0.48);
      torso.castShadow = true;
      torso.userData = { agentId: cfg.id };
      g.add(torso);
      clickableMeshes.push(torso);

      const head = new THREE.Mesh(new THREE.SphereGeometry(0.18, 16, 16), skinMat);
      head.position.set(0, 1.14, 0.48);
      head.castShadow = true;
      head.userData = { agentId: cfg.id };
      g.add(head);
      clickableMeshes.push(head);

      const hair = new THREE.Mesh(
        new THREE.SphereGeometry(0.185, 14, 14, 0, Math.PI * 2, 0, Math.PI * 0.55),
        new THREE.MeshStandardMaterial({ color: cfg.hairColor, roughness: 0.7 })
      );
      hair.position.set(0, 1.16, 0.48);
      g.add(hair);

      scene.add(g);
      deskObjects[cfg.id] = {
        group: g,
        ring,
        head,
        labelWorldPos: new THREE.Vector3(cfg.pos[0], cfg.labelY, cfg.pos[2]),
      };
    }

    // Thick Glowing Floor Highway Ribbons connecting Zones
    function addFloorTrack(p1: THREE.Vector3, p2: THREE.Vector3, color: number) {
      const dist = p1.distanceTo(p2);
      const mid = p1.clone().add(p2).multiplyScalar(0.5);
      const track = new THREE.Mesh(
        new THREE.CylinderGeometry(0.045, 0.045, dist, 8),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.42 })
      );
      track.position.set(mid.x, 0.04, mid.z);
      track.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), p2.clone().sub(p1).normalize());
      scene.add(track);
    }

    for (const [fromId, toId, col] of FLOW_TRACKS) {
      const a = deskObjects[fromId]?.group.position;
      const b = deskObjects[toId]?.group.position;
      if (a && b) addFloorTrack(a, b, col);
    }
    addFloorTrack(deskObjects["action_execution"].group.position, new THREE.Vector3(...VAULT_POS), 0x0284c7);
    addFloorTrack(deskObjects["decision_engine"].group.position, new THREE.Vector3(...BRAIN_POS), 0x4f46e5);

    // 3 Ambient Traveling Capsule Packets (Blue, Orange, Emerald) showing live multi-zone workflow
    const packetColors = [0x2563eb, 0xf97316, 0x10b981];
    const packetPairs: Array<[THREE.Vector3, THREE.Vector3]> = [
      [deskObjects["goal_understanding"].group.position, deskObjects["planning"].group.position],
      [deskObjects["tool_selection"].group.position, deskObjects["observation_processing"].group.position],
      [deskObjects["evaluation_reflection"].group.position, deskObjects["final_report"].group.position],
    ];
    const ambientPackets = packetColors.map((col) => {
      const m = new THREE.Mesh(
        new THREE.SphereGeometry(0.14, 12, 12),
        new THREE.MeshBasicMaterial({ color: col })
      );
      scene.add(m);
      return m;
    });

    // Primary Highlighted Replay/Live Packet
    const pulseSphere = new THREE.Mesh(
      new THREE.SphereGeometry(0.21, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0x2563eb })
    );
    pulseSphere.position.set(0, -5, 0);
    scene.add(pulseSphere);

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downX = 0;
    let downY = 0;

    function onPointerDown(e: PointerEvent) {
      downX = e.clientX;
      downY = e.clientY;
    }

    function onPointerUp(e: PointerEvent) {
      const moved = Math.hypot(e.clientX - downX, e.clientY - downY);
      if (moved < 6 && container) {
        const rect = container.getBoundingClientRect();
        pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(clickableMeshes, false);
        if (hits.length > 0) {
          const hitId = hits[0].object.userData?.agentId;
          if (hitId) onSelectRef.current(hitId);
        }
      }
    }

    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onPointerDown);
    dom.addEventListener("pointerup", onPointerUp);

    const resizeObserver = new ResizeObserver(() => {
      if (!container) return;
      const w = container.clientWidth || 960;
      const h = container.clientHeight || 560;
      setContainerSize({ w, h });
      const asp = w / h;
      camera.left = (-frustumSize * asp) / 2;
      camera.right = (frustumSize * asp) / 2;
      camera.top = frustumSize / 2;
      camera.bottom = -frustumSize / 2;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    let rafId = 0;
    const clock = new THREE.Clock();
    const projVec = new THREE.Vector3();
    let frameCounter = 0;

    function animate() {
      rafId = requestAnimationFrame(animate);
      const t = clock.getElapsedTime();
      controls.update();

      brainCore.rotation.y = t * 0.65;
      brainCore.position.y = 1.35 + Math.sin(t * 2) * 0.05;
      (floorRing.material as THREE.MeshBasicMaterial).opacity = 0.45 + 0.3 * Math.sin(t * 3);

      // Move ambient workflow packets along zone highways
      ambientPackets.forEach((pkt, idx) => {
        const [p1, p2] = packetPairs[idx];
        const prog = ((t * 0.42 + idx * 0.33) % 1);
        pkt.position.set(
          THREE.MathUtils.lerp(p1.x, p2.x, prog),
          0.16,
          THREE.MathUtils.lerp(p1.z, p2.z, prog)
        );
      });

      const currActive = activeRef.current;
      const currSelected = selectedRef.current;
      const rtMap = runtimeRef.current;

      for (const cfg of DESK_LAYOUTS) {
        const obj = deskObjects[cfg.id];
        if (!obj) continue;
        const st = rtMap[cfg.id]?.status || "idle";
        const isSel = currSelected === cfg.id;
        const isAct = currActive === cfg.id || st === "working";

        const ringMat = obj.ring.material as THREE.MeshBasicMaterial;
        if (isAct) {
          ringMat.color.setHex(0x2563eb);
          ringMat.opacity = 0.7 + 0.25 * Math.sin(t * 5);
          obj.head.position.y = 1.14 + Math.abs(Math.sin(t * 5)) * 0.08;
        } else if (st === "paused") {
          ringMat.color.setHex(0xf59e0b);
          ringMat.opacity = 0.8;
          obj.head.position.y = 1.14;
        } else if (st === "error") {
          ringMat.color.setHex(0xef4444);
          ringMat.opacity = 0.8;
          obj.head.position.y = 1.14;
        } else if (isSel) {
          ringMat.color.setHex(0x4f46e5);
          ringMat.opacity = 0.75;
          obj.head.position.y = 1.14;
        } else if (st === "done") {
          ringMat.color.setHex(0x10b981);
          ringMat.opacity = 0.35;
          obj.head.position.y = 1.14;
        } else {
          ringMat.opacity = 0.0;
          obj.head.position.y = 1.14;
        }
      }

      const srcObj = flowSourceRef.current ? deskObjects[flowSourceRef.current] : null;
      const dstObj = (flowTargetRef.current || currActive) ? deskObjects[(flowTargetRef.current || currActive)!] : null;
      if (dstObj) {
        const startPos = srcObj ? srcObj.group.position : new THREE.Vector3(...BRAIN_POS);
        const endPos = dstObj.group.position;
        const progress = (t * 0.9) % 1;
        pulseSphere.position.set(
          THREE.MathUtils.lerp(startPos.x, endPos.x, progress),
          0.38 + Math.sin(progress * Math.PI) * 0.5,
          THREE.MathUtils.lerp(startPos.z, endPos.z, progress)
        );
      } else {
        pulseSphere.position.set(0, -5, 0);
      }

      renderer.render(scene, camera);

      frameCounter++;
      if (frameCounter % 2 === 0 && container) {
        const w = container.clientWidth;
        const h = container.clientHeight;
        const nextCoords: Record<string, { x: number; y: number }> = {};

        for (const cfg of DESK_LAYOUTS) {
          projVec.copy(deskObjects[cfg.id].labelWorldPos).project(camera);
          nextCoords[cfg.id] = {
            x: (projVec.x * 0.5 + 0.5) * w,
            y: (-projVec.y * 0.5 + 0.5) * h,
          };
        }
        projVec.set(BRAIN_POS[0], 2.7, BRAIN_POS[2]).project(camera);
        nextCoords["__brain"] = { x: (projVec.x * 0.5 + 0.5) * w, y: (-projVec.y * 0.5 + 0.5) * h };

        projVec.set(VAULT_POS[0], 2.3, VAULT_POS[2]).project(camera);
        nextCoords["__vault"] = { x: (projVec.x * 0.5 + 0.5) * w, y: (-projVec.y * 0.5 + 0.5) * h };

        setLabelCoords(nextCoords);
      }
    }
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      dom.removeEventListener("pointerdown", onPointerDown);
      dom.removeEventListener("pointerup", onPointerUp);
      controls.dispose();
      renderer.dispose();
      if (dom.parentNode === container) container.removeChild(dom);
    };
  }, []);

  const dotColor = (status: AgentRuntimeState["status"]) => {
    if (status === "working") return "bg-blue-600 animate-pulse";
    if (status === "done") return "bg-emerald-500";
    if (status === "paused") return "bg-amber-500 animate-ping";
    if (status === "error") return "bg-rose-500";
    return "bg-orange-500";
  };

  return (
    <div className="relative h-[560px] w-full overflow-hidden rounded-2xl border border-[#e3d7e8] bg-[#f4edf6] shadow-sm select-none">
      {/* Three.js Canvas */}
      <div ref={mountRef} className="h-full w-full cursor-grab active:cursor-grabbing" />

      {/* Top Controls Strip */}
      <div className="absolute left-3 right-3 top-3 z-20 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
        <div className="pointer-events-auto flex flex-wrap items-center gap-2">
          <span className="rounded-lg bg-white/95 px-3 py-1.5 text-[11px] font-semibold text-slate-700 shadow-sm border border-slate-200">
            Left-drag: Rotate · Right-drag: Pan · Scroll: Zoom · Click desk: Inspect
          </span>
          <div className="flex items-center gap-1 rounded-lg bg-white/95 p-1 shadow-sm border border-slate-200 text-xs">
            <button onClick={() => adjustZoom(0.2)} className="rounded px-2 py-0.5 font-bold text-slate-700 hover:bg-slate-100">+</button>
            <button onClick={() => adjustZoom(-0.2)} className="rounded px-2 py-0.5 font-bold text-slate-700 hover:bg-slate-100">−</button>
            <button onClick={resetCamera} className="rounded px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-100">Reset</button>
          </div>
        </div>

        {onToggleReplay && (
          <button
            onClick={onToggleReplay}
            className={`pointer-events-auto rounded-lg px-3.5 py-1.5 text-xs font-semibold shadow-sm transition ${
              isReplaying
                ? "bg-amber-500 text-white hover:bg-amber-600"
                : "bg-[#2563EB] text-white hover:bg-blue-700"
            }`}
          >
            {isReplaying ? "⏹ Stop Flow Replay" : "▶ Replay Working Flow"}
          </button>
        )}
      </div>

      {/* Live Replay Step Ticker */}
      {replayCaption && (
        <div className="pointer-events-none absolute left-1/2 bottom-3 z-20 -translate-x-1/2 rounded-full bg-slate-900/95 px-4 py-1.5 text-xs font-medium text-white shadow-lg border border-slate-700">
          {replayCaption}
        </div>
      )}

      {/* Projected Shared Brain Pill */}
      {labelCoords["__brain"] && (
        <div
          style={{ left: labelCoords["__brain"].x, top: labelCoords["__brain"].y }}
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-1/2 rounded-lg border border-indigo-200 bg-white/95 px-2.5 py-1 text-[11px] shadow-md"
        >
          <div className="font-semibold text-slate-900">Shared Brain</div>
          <div className="text-[10px] text-slate-500">
            Iter {brainStats.iteration} · {brainStats.coverage}% cov · {brainStats.evidence}% evid
          </div>
        </div>
      )}

      {/* Projected RAG Vault Pill */}
      {labelCoords["__vault"] && (
        <div
          style={{ left: labelCoords["__vault"].x, top: labelCoords["__vault"].y }}
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-1/2 rounded-lg border border-blue-200 bg-white/95 px-2.5 py-1 text-[11px] shadow-md"
        >
          <div className="font-semibold text-slate-900">RAG Vault</div>
          <div className="text-[10px] text-slate-500">
            {ragStats.chunks} chunks · {ragStats.docs} docs
          </div>
        </div>
      )}

      {/* Projected Clickable Agent Name Pills */}
      {DESK_LAYOUTS.map((cfg) => {
        const pt = labelCoords[cfg.id];
        if (!pt) return null;
        const st = runtimeByAgent[cfg.id]?.status || "idle";
        const isSel = selectedAgentId === cfg.id;
        return (
          <button
            key={cfg.id}
            onClick={() => onSelectAgent(cfg.id)}
            style={{ left: pt.x, top: pt.y }}
            className={`absolute z-10 -translate-x-1/2 -translate-y-1/2 flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold shadow-md transition hover:scale-105 ${
              isSel
                ? "border-2 border-blue-600 bg-blue-50 text-blue-950"
                : "border border-slate-200 bg-white/95 text-slate-800"
            }`}
          >
            <span className={`h-2 w-2 rounded-full ${dotColor(st)}`} />
            <span>{cfg.shortLabel}</span>
          </button>
        );
      })}

      {/* Dark Floating Action Callout placed cleanly left-of-Director or safely clamped without covering other desks */}
      {callouts.slice(0, 1).map((c, idx) => {
        const pt = labelCoords[c.agentId];
        if (!pt) return null;
        const offsetX = c.agentId === "decision_engine" ? -155 : 0;
        const offsetY = c.agentId === "decision_engine" ? -44 : 38;
        const clampedX = Math.max(155, Math.min(containerSize.w - 155, pt.x + offsetX));
        const clampedY = Math.max(76, Math.min(containerSize.h - 56, pt.y + offsetY));
        return (
          <div
            key={`${c.agentId}-${idx}`}
            style={{ left: clampedX, top: clampedY }}
            className="absolute z-20 flex -translate-x-1/2 items-center gap-3 rounded-xl bg-[#111827]/95 px-3 py-2 text-white shadow-xl border border-slate-700"
          >
            <div className="max-w-[185px]">
              <div className="text-[11px] font-bold text-slate-100">{c.agentLabel}</div>
              <div className="truncate text-[11px] text-slate-300">{c.text}</div>
            </div>
            <button
              onClick={c.onAction}
              className="shrink-0 rounded-lg bg-[#2563EB] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-500"
            >
              {c.actionLabel} ▸
            </button>
          </div>
        );
      })}
    </div>
  );
}
