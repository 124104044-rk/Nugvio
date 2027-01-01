// Loaded by react-scripts before every test file.
// jsdom (Jest's fake browser) has no TextEncoder/TextDecoder, but react-router needs them.
import { TextDecoder, TextEncoder } from "util";

if (!global.TextEncoder) global.TextEncoder = TextEncoder;
if (!global.TextDecoder) global.TextDecoder = TextDecoder;
