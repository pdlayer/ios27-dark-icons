#!/usr/bin/env node
import fs from 'node:fs';
import { optimize } from 'svgo';
import { Resvg } from '@resvg/resvg-js';

const [inputPath, outputPath, sizeArg] = process.argv.slice(2);
if (!inputPath || !outputPath) {
  console.error('Usage: node svg_render.mjs <input.svg> <output.png> [size]');
  process.exit(1);
}

const size = Number(sizeArg) || 512;
let rawSvg = fs.readFileSync(inputPath, 'utf8');

// Fix Figma-exported mask-type:alpha where mask paths use fill="#000" or gradient,
// which resvg evaluates as luminance mask and dims/hides the masked artwork.
rawSvg = rawSvg.replace(
  /<mask\b[^>]*mask-type:\s*alpha[^>]*>[\s\S]*?<\/mask>/gi,
  (maskBlock) =>
    maskBlock
      .replace(/style="[^"]*mask-type:\s*alpha[^"]*"/gi, '')
      .replace(/fill="(?!none\b)[^"]+"/gi, 'fill="#ffffff"')
);

const optimized = optimize(rawSvg, {
  path: inputPath,
  multipass: true,
  plugins: [
    {
      name: 'preset-default',
      params: {
        overrides: {
          cleanupIds: false,
          inlineStyles: false,
          removeUnknownsAndDefaults: false,
        },
      },
    },
  ],
});

const resvg = new Resvg(optimized.data, {
  fitTo: { mode: 'width', value: size },
  background: 'rgba(0, 0, 0, 0)',
});

fs.writeFileSync(outputPath, resvg.render().asPng());
