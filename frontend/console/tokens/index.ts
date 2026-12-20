import tokens from './tokens.json'

/** For places that need raw values in JS (charts, WebGL, canvas). Never hard-code colours. */
export const color = tokens.color
export const radius = tokens.radius.base
export const font = tokens.font
export type ColorName = keyof typeof tokens.color
