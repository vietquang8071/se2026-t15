import { Ajv2020 } from "ajv/dist/2020.js";
import * as formats from "ajv-formats";
import errorSchema from "./contract/error.json" with { type: "json" };
import responseSchema from "./contract/response.json" with { type: "json" };

const validator = new Ajv2020();
formats.default.default(validator);

export const isLlmResponse = validator.compile(responseSchema);
export const isLlmError = validator.compile(errorSchema);
