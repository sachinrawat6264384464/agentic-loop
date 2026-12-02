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
  zoneColor: number;
  labelY: number;
  labelDx?: number;
}

// Carefully spaced positions so projected isometric pills do not collide
const DESK_LAYOUTS: DeskLayout[] = [
  // Zone 1: Intake & Plan (Blue - back-left)
  { id: "goal_understanding", shortLabel: "Goal Agent", pos: [-8.2, 0, -4.4], rotY: 0, shirtColor: 0x2563eb, zoneColor: 0x2563eb, labelY: 1.95 },
  { id: "planning", shortLabel: "Planner", pos: [-4.0, 0, -4.4], rotY: 0, shirtColor: 0x1d4ed8, zoneColor: 0x2563eb, labelY: 1.95 },

  // Zone 2: Research & Tools (Orange - center-left)
  { id: "tool_selection", shortLabel: "Tool Router", pos: [-5.4, 0, 0.4], rotY: 0, shirtColor: 0xea580c, zoneColor: 0xea580c, labelY: 1.95 },
  { id: "action_execution", shortLabel: "Action Runner", pos: [-1.4, 0, 0.8], rotY: 0, shirtColor: 0xf97316, zoneColor: 0xea580c, labelY: 1.95 },
  { id: "observation_processing", shortLabel: "Observer", pos: [2.4, 0, 0.6], rotY: 0, shirtColor: 0xea580c, zoneColor: 0xea580c, labelY: 1.95 },

  // Zone 3: Reflect & HITL (Emerald - front-center)
  { id: "evaluation_reflection", shortLabel: "Evaluator", pos: [-0.8, 0, 5.1], rotY: 0, shirtColor: 0x059669, zoneColor: 0x10b981, labelY: 1.95 },
  { id: "human_approval_gate", shortLabel: "HITL Gate", pos: [3.2, 0, 5.1], rotY: 0, shirtColor: 0xd97706, zoneColor: 0x10b981, labelY: 1.95 },

  // Director / Decision Command Desk (Top-Right Indigo/Charcoal)
  { id: "decision_engine", shortLabel: "Director (Decision)", pos: [6.4, 0, -4.0], rotY: -Math.PI / 6, shirtColor: 0x1e293b, zoneColor: 0x4f46e5, labelY: 2.05 },

  // Zone 4: Verify & Synthesis (Emerald/Teal - right)
  { id: "citation_verifier", shortLabel: "Verifier", pos: [7.2, 0, 0.8], rotY: 0, shirtColor: 0x059669, zoneColor: 0x10b981, labelY: 1.95 },
  { id: "final_report", shortLabel: "Report Writer", pos: [7.6, 0, 4.9], rotY: 0, shirtColor: 0x0f766e, zoneColor: 0x10b981, labelY: 1.95 },
];

const BRAIN_POS: [number, number, number] = [2.6, 0, -2.5];
const VAULT_POS: [number, number, number] = [-9.2, 0, 4.2];

// Sequential agentic pipeline path for clear visual flow
const PIPELINE_CONDUITS: Array<[string, string, number]> = [
  ["goal_understanding", "planning", 0x3b82f6],
  ["planning", "tool_selection", 0x6366f1],
  ["tool_selection", "action_execution", 0xf97316],
  ["action_execution", "observation_processing", 0xf97316],
  ["observation_processing", "evaluation_reflection", 0x10b981],
  ["evaluation_reflection", "decision_engine", 0x4f46e5],
  ["decision_engine", "human_approval_gate", 0xf59e0b],
  ["decision_engine", "citation_verifier", 0x10b981],
  ["citation_verifier", "final_report", 0x0f766e],
];

function createFloorLabelMesh(text: string, colorHex: string, width = 4.6): THREE.Mesh {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 96;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = "700 32px Inter, system-ui, sans-serif";
    ctx.fillStyle = colorHex;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 12, 48);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, width * (96 / 512)), mat);
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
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

  const resetCamera = () => {
    const cam = cameraRef.current;
    const ctrl = controlsRef.current;
    if (!cam || !ctrl) return;
    ctrl.target.set(0, 0, 0.4);
    cam.position.set(17, 15.5, 17);
    cam.zoom = 1;
    cam.updateProjectionMatrix();
    ctrl.update();
  };

  const adjustZoom = (delta: number) => {
    const cam = cameraRef.current;
    if (!cam) return;
    cam.zoom = Math.max(0.65, Math.min(2.2, +(cam.zoom + delta).toFixed(2)));
    cam.updateProjectionMatrix();
  };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf1f3fa);

    const width = container.clientWidth || 960;
    const height = container.clientHeight || 560;
    setContainerSize({ w: width, h: height });

    const aspect = width / height;
    const frustumSize = 16.5;

    const camera = new THREE.OrthographicCamera(
      (-frustumSize * aspect) / 2,
      (frustumSize * aspect) / 2,
      frustumSize / 2,
      -frustumSize / 2,
      0.1,
      120
    );
    camera.position.set(17, 15.5, 17);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "default" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);

    // Real OrbitControls: Left-drag rotate, Right-drag/Shift-drag pan, Wheel zoom
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0, 0.4);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enableRotate = true;
    controls.enablePan = true;
    controls.enableZoom = true;
    controls.minZoom = 0.65;
    controls.maxZoom = 2.2;
    controls.minPolarAngle = 0.35;
    controls.maxPolarAngle = Math.PI / 2.25;
    controls.screenSpacePanning = true;
    controls.update();
    controlsRef.current = controls;

    // Lighting
    const hemiLight = new THREE.HemisphereLight(0xffffff, 0xdce3f2, 1.38);
    scene.add(hemiLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 1.15);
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

    // Floor Slab + Grid
    const floor = new THREE.Mesh(
      new THREE.BoxGeometry(24, 0.4, 16),
      new THREE.MeshStandardMaterial({ color: 0xf7f8fc, roughness: 0.9 })
    );
    floor.position.set(0, -0.2, 0.6);
    floor.receiveShadow = true;
    scene.add(floor);

    const grid = new THREE.GridHelper(24, 24, 0xdde3f0, 0xe9edf7);
    grid.position.set(0, 0.01, 0.6);
    scene.add(grid);

    // Back L-Shaped Office Walls
    const wallMat = new THREE.MeshStandardMaterial({ color: 0xfdfdff, roughness: 0.85 });
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(24, 4.8, 0.25), wallMat);
    backWall.position.set(0, 2.4, -7.4);
    backWall.receiveShadow = true;
    scene.add(backWall);

    const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.25, 4.8, 16), wallMat);
    leftWall.position.set(-12, 2.4, 0.6);
    leftWall.receiveShadow = true;
    scene.add(leftWall);

    // Dark Wallboards
    const boardMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.4 });
    const leftBoard = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.9, 5.2), boardMat);
    leftBoard.position.set(-11.82, 2.5, -2.5);
    scene.add(leftBoard);

    const rightBoard = new THREE.Mesh(new THREE.BoxGeometry(6.6, 1.85, 0.08), boardMat);
    rightBoard.position.set(6.0, 2.55, -7.22);
    scene.add(rightBoard);

    // Zone Mats + Crisp Floor Labels
    function addZoneMat(x: number, z: number, w: number, depth: number, fill: number, border: number, title: string, titleColor: string) {
      const matMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(w, depth),
        new THREE.MeshBasicMaterial({ color: fill, transparent: true, opacity: 0.88 })
      );
      matMesh.rotation.x = -Math.PI / 2;
      matMesh.position.set(x, 0.018, z);
      scene.add(matMesh);

      const edges = new THREE.EdgesGeometry(new THREE.BoxGeometry(w, 0.01, depth));
      const line = new THREE.LineSegments(
        edges,
        new THREE.LineBasicMaterial({ color: border, transparent: true, opacity: 0.45 })
      );
      line.position.set(x, 0.022, z);
      scene.add(line);

      const label = createFloorLabelMesh(title, titleColor, 5.2);
      label.position.set(x - w / 2 + 2.75, 0.026, z + depth / 2 - 0.38);
      scene.add(label);
    }

    addZoneMat(-6.1, -4.3, 8.8, 3.8, 0xeef3ff, 0x3b82f6, "INTAKE & PLAN", "#1D4ED8");
    addZoneMat(-1.5, 0.7, 12.2, 3.9, 0xfff3eb, 0xf97316, "RESEARCH & TOOLS", "#C2410C");
    addZoneMat(3.4, 5.0, 12.2, 3.8, 0xecfbf3, 0x10b981, "REFLECT · VERIFY · REPORT", "#047857");
    addZoneMat(6.4, -4.0, 5.6, 3.8, 0xf1f5f9, 0x4f46e5, "COMMAND", "#3730A3");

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
    addPlant(-10.8, -6.4);
    addPlant(-0.8, -6.4);
    addPlant(10.8, -6.4);
    addPlant(-10.8, 7.2);
    addPlant(10.8, 7.2);

    // 3D RAG Vault
    const vaultGroup = new THREE.Group();
    vaultGroup.position.set(...VAULT_POS);
    const vaultBodyMat = new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.35, metalness: 0.25 });
    const vaultRingMat = new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      emissive: 0x0284c7,
      emissiveIntensity: 0.6,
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

    // 3D Shared Brain Pedestal + Spinning Neural Sphere
    const brainGroup = new THREE.Group();
    brainGroup.position.set(...BRAIN_POS);
    const pedestalMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.4 });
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
      new THREE.MeshBasicMaterial({ color: 0xf59e0b, side: THREE.DoubleSide, transparent: true, opacity: 0.75 })
    );
    floorRing.rotation.x = -Math.PI / 2;
    floorRing.position.y = 0.03;
    brainGroup.add(floorRing);

    const brainCore = new THREE.Group();
    brainCore.position.y = 1.35;
    const wireSphere = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.58, 1),
      new THREE.MeshBasicMaterial({ color: 0x3b82f6, wireframe: true, transparent: true, opacity: 0.65 })
    );
    brainCore.add(wireSphere);

    const nodeGeo = new THREE.SphereGeometry(0.065, 10, 10);
    const blueNodeMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, emissive: 0x1d4ed8, emissiveIntensity: 0.5 });
    const orangeNodeMat = new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xea580c, emissiveIntensity: 0.5 });
    const posAttr = wireSphere.geometry.attributes.position;
    for (let i = 0; i < Math.min(posAttr.count, 24); i++) {
      const node = new THREE.Mesh(nodeGeo, i % 3 === 0 ? orangeNodeMat : blueNodeMat);
      node.position.set(posAttr.getX(i), posAttr.getY(i), posAttr.getZ(i));
      brainCore.add(node);
    }
    brainGroup.add(brainCore);
    scene.add(brainGroup);

    // Build 10 Interactive Agent Desks
    const clickableMeshes: THREE.Object3D[] = [];
    const deskObjects: Record<
      string,
      {
        group: THREE.Group;
        ring: THREE.Mesh;
        head: THREE.Mesh;
        screenMat1: THREE.MeshStandardMaterial;
        screenMat2: THREE.MeshStandardMaterial;
        labelWorldPos: THREE.Vector3;
      }
    > = {};

    const woodMat = new THREE.MeshStandardMaterial({ color: 0xe8d5c4, roughness: 0.75 });
    const legMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5 });
    const monitorFrameMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4 });
    const chairMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xd99b78, roughness: 0.65 });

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

      const screenMat1 = new THREE.MeshStandardMaterial({ color: 0x1e293b, emissive: 0x0f172a, emissiveIntensity: 0.4 });
      const screenMat2 = new THREE.MeshStandardMaterial({ color: 0x1e293b, emissive: 0x0f172a, emissiveIntensity: 0.4 });
      for (const [idx, mx] of [-0.42, 0.42].entries()) {
        const mon = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.44, 0.05), monitorFrameMat);
        mon.position.set(mx, 1.05, -0.45);
        mon.rotation.y = idx === 0 ? 0.12 : -0.12;
        mon.castShadow = true;
        mon.userData = { agentId: cfg.id };
        g.add(mon);
        clickableMeshes.push(mon);

        const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.36), idx === 0 ? screenMat1 : screenMat2);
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

      scene.add(g);
      deskObjects[cfg.id] = {
        group: g,
        ring,
        head,
        screenMat1,
        screenMat2,
        labelWorldPos: new THREE.Vector3(cfg.pos[0], cfg.labelY, cfg.pos[2]),
      };
    }

    // Sequential Agentic Loop Conduits on the Floor
    for (const [fromId, toId, col] of PIPELINE_CONDUITS) {
      const a = deskObjects[fromId]?.group.position;
      const b = deskObjects[toId]?.group.position;
      if (!a || !b) continue;
      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(a.x, 0.045, a.z),
        new THREE.Vector3(b.x, 0.045, b.z),
      ]);
      scene.add(
        new THREE.Line(
          lineGeo,
          new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.42 })
        )
      );
    }

    // Conduit from Action Runner to RAG Vault + Decision Engine to Shared Brain
    const actionPos = deskObjects["action_execution"].group.position;
    scene.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(actionPos.x, 0.045, actionPos.z),
          new THREE.Vector3(VAULT_POS[0], 0.045, VAULT_POS[2]),
        ]),
        new THREE.LineBasicMaterial({ color: 0x0284c7, transparent: true, opacity: 0.45 })
      )
    );
    const dirPos = deskObjects["decision_engine"].group.position;
    scene.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(dirPos.x, 0.045, dirPos.z),
          new THREE.Vector3(BRAIN_POS[0], 0.045, BRAIN_POS[2]),
        ]),
        new THREE.LineBasicMaterial({ color: 0x4f46e5, transparent: true, opacity: 0.55 })
      )
    );

    // Animated Glowing Data Packet Sphere
    const pulseSphere = new THREE.Mesh(
      new THREE.SphereGeometry(0.18, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0x2563eb })
    );
    pulseSphere.position.set(0, -5, 0);
    scene.add(pulseSphere);

    // Click detection (only trigger when mouse moved < 6px so orbit/pan drags never accidentally click)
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
          ringMat.opacity = 0.65 + 0.3 * Math.sin(t * 5);
          obj.head.position.y = 1.14 + Math.abs(Math.sin(t * 5)) * 0.08;
          obj.screenMat1.emissive.setHex(0x2563eb);
          obj.screenMat2.emissive.setHex(0x10b981);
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
          ringMat.opacity = 0.7;
          obj.head.position.y = 1.14;
        } else if (st === "done") {
          ringMat.color.setHex(0x10b981);
          ringMat.opacity = 0.32;
          obj.head.position.y = 1.14;
          obj.screenMat1.emissive.setHex(0x065f46);
          obj.screenMat2.emissive.setHex(0x1e3a8a);
        } else {
          ringMat.opacity = 0.0;
          obj.head.position.y = 1.14;
          obj.screenMat1.emissive.setHex(0x0f172a);
          obj.screenMat2.emissive.setHex(0x0f172a);
        }
      }

      // Animate packet between flowSource -> flowTarget (or Shared Brain -> Active Agent)
      const srcObj = flowSourceRef.current ? deskObjects[flowSourceRef.current] : null;
      const dstObj = (flowTargetRef.current || currActive) ? deskObjects[(flowTargetRef.current || currActive)!] : null;
      if (dstObj) {
        const startPos = srcObj ? srcObj.group.position : new THREE.Vector3(...BRAIN_POS);
        const endPos = dstObj.group.position;
        const progress = (t * 0.85) % 1;
        pulseSphere.position.set(
          THREE.MathUtils.lerp(startPos.x, endPos.x, progress),
          0.4 + Math.sin(progress * Math.PI) * 0.55,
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
        // Offset Shared Brain pill clearly above the sphere so it doesn't cover the sphere
        projVec.set(BRAIN_POS[0], 2.75, BRAIN_POS[2]).project(camera);
        nextCoords["__brain"] = { x: (projVec.x * 0.5 + 0.5) * w, y: (-projVec.y * 0.5 + 0.5) * h };

        projVec.set(VAULT_POS[0], 2.35, VAULT_POS[2]).project(camera);
        nextCoords["__vault"] = { x: (projVec.x * 0.5 + 0.5) * w, y: (-projVec.y * 0.5 + 0.5) * h };

        projVec.set(6.0, 2.75, -7.0).project(camera);
        nextCoords["__board"] = { x: (projVec.x * 0.5 + 0.5) * w, y: (-projVec.y * 0.5 + 0.5) * h };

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
    return "bg-slate-400";
  };

  return (
    <div className="relative h-[560px] w-full overflow-hidden rounded-2xl border border-slate-200 bg-[#f1f3fa] shadow-sm select-none">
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

      {/* Projected Wallboard Overlay */}
      {labelCoords["__board"] && (
        <div
          style={{ left: labelCoords["__board"].x, top: labelCoords["__board"].y }}
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-1/2 rounded-lg bg-slate-900/95 px-3 py-1.5 text-[10px] text-white shadow-md"
        >
          <div className="font-semibold tracking-wider text-slate-400">PIPELINE TODAY</div>
          <div className="mt-0.5 flex gap-3 font-mono font-bold">
            <span>TOTAL {pipelineStats.total}</span>
            <span className="text-sky-400">RUN {pipelineStats.running}</span>
            <span className="text-emerald-400">DONE {pipelineStats.completed}</span>
            <span className="text-rose-400">ERR {pipelineStats.failed}</span>
          </div>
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

      {/* Dark Floating Callout Popups clamped safely inside canvas below top toolbar */}
      {callouts.slice(0, 1).map((c, idx) => {
        const pt = labelCoords[c.agentId];
        if (!pt) return null;
        const clampedX = Math.max(150, Math.min(containerSize.w - 150, pt.x));
        const clampedY = Math.max(82, Math.min(containerSize.h - 60, pt.y + 34));
        return (
          <div
            key={`${c.agentId}-${idx}`}
            style={{ left: clampedX, top: clampedY }}
            className="absolute z-20 flex -translate-x-1/2 items-center gap-3 rounded-xl bg-[#111827]/95 px-3 py-2 text-white shadow-xl border border-slate-700"
          >
            <div className="max-w-[195px]">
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
