import assert from 'node:assert/strict'
import {streamCheck} from './src/streamCheck.ts'
const row=(n,session_id='a')=>({session_id,sequence_start:n,sequence:n+1,samples:[1,2]})
const note=rows=>streamCheck(rows,true,true)[1]
assert.match(note([row(0),row(2)]),/No gaps/)
assert.match(note([row(0),row(6)]),/4 missing/)
assert.match(note([row(0),row(0)]),/unknown/)
assert.match(note([row(0),row(6,'b')]),/second frame/)
assert.match(note([{...row(0),samples:[0,0]}]),/1 constant/)
assert.match(note([{...row(0),simulated:true}]),/cannot verify/)
assert.match(streamCheck([row(0)],true,false)[0],/Waiting/)
assert.match(streamCheck([],false,false)[0],/disconnected/)
console.log('8 stream checks passed')
