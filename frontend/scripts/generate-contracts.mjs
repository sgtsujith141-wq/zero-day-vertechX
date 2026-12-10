import fs from 'node:fs'
import path from 'node:path'
import { compile } from 'json-schema-to-typescript'

const schemaDir = path.resolve(import.meta.dirname, '../../backend/schemas/json')
const outDir = path.resolve(import.meta.dirname, '../src/types/generated/schemas')
const barrelFile = path.resolve(import.meta.dirname, '../src/types/generated/backendSchemas.ts')

fs.mkdirSync(outDir, { recursive: true })

const files = fs
  .readdirSync(schemaDir)
  .filter((f) => f.endsWith('.v1.json'))
  .sort()

const barrelExports = [
  '/* eslint-disable */',
  '/**',
  ' * AUTO-GENERATED barrel from ../backend/schemas/json/*.v1.json (v1.0.0)',
  ' * Do NOT edit manually. Re-run `npm run generate:contracts` after backend schema updates.',
  ' */',
  '',
]

for (const file of files) {
  const modelName = file.replace('.v1.json', '')
  const schema = JSON.parse(fs.readFileSync(path.join(schemaDir, file), 'utf8'))
  const ts = await compile(schema, schema.title || modelName, {
    bannerComment:
      '/* eslint-disable */\n/** AUTO-GENERATED from backend/schemas/json/' + file + ' */',
    additionalProperties: false,
    ignoreMinAndMaxItems: true,
    style: { singleQuote: true, semi: false },
  })
  fs.writeFileSync(path.join(outDir, `${modelName}.ts`), ts, 'utf8')
  barrelExports.push(`export type { ${modelName} } from './schemas/${modelName}'`)
}

barrelExports.push(
  '',
  '// Shared sub-models & enums re-exported cleanly',
  "export type { AbilitySpread, ExpectedScore } from './schemas/FairnessReport'",
  "export type { OptionLabel, QuestionOption } from './schemas/QuestionContent'",
  "export type { PaperStatus } from './schemas/Paper'",
  "export type { ConnectivityStatus } from './schemas/Centre'",
  "export type { ApprovalDecision } from './schemas/TrusteeApproval'",
  "export type { TokenShare } from './schemas/ReleaseToken'",
  "export type { AuditAction } from './schemas/AuditEvent'",
  "export type { LeakItemMatch, LeakItemMatchType, LeakSourceClass, PaperAttribution, SetterAttribution } from './schemas/LeakReport'",
  "export type { CheckStatus, ComplianceCheck } from './schemas/ComplianceResult'",
  ''
)

fs.writeFileSync(barrelFile, barrelExports.join('\n'), 'utf8')
console.log(`Generated ${files.length} schema modules + barrel -> ${barrelFile}`)
