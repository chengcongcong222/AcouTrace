import {go,info,close} from './browser.mjs';
try{if(process.argv[2])await go(process.argv[2]);console.log(JSON.stringify(await info(),null,2))}finally{close()}
