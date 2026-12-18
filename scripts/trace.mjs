import {readFileSync} from 'node:fs'
import {traceQuantity} from '../web/quantity.mjs'
process.stdout.write(JSON.stringify(traceQuantity(JSON.parse(readFileSync(0,'utf8')))))
