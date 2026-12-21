import type { ComponentType } from "react";
import { AskScene, CiteScene, EmbedScene, StyleScene } from "./ChatScenes";
import { SIZE } from "./sizes";
import type { SceneProps } from "./Stage";
import { AddScene, CreateScene, KeysScene } from "./StartScenes";
import { CardsScene, DeckScene, StudioScene } from "./StudioScenes";

/** Ảnh minh hoạ động của từng bước trong "Hướng dẫn dùng sổ tay" (Cài đặt → Giới thiệu). */
export const SCENES = {
  keys: KeysScene,
  create: CreateScene,
  add: AddScene,
  ask: AskScene,
  cite: CiteScene,
  style: StyleScene,
  embed: EmbedScene,
  studio: StudioScene,
  deck: DeckScene,
  cards: CardsScene,
} satisfies Record<keyof typeof SIZE, ComponentType<SceneProps>>;

export type SceneId = keyof typeof SCENES;

/** Tỉ lệ rộng / cao của khung (để hộp thoại xem to vừa màn hình). */
export const sceneRatio = (id: SceneId) => SIZE[id][0] / SIZE[id][1];
