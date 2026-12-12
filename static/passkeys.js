(() => {
    "use strict";
    const decode=s=>Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/").padEnd(Math.ceil(s.length/4)*4,"=")),c=>c.charCodeAt(0));
    const encode=b=>b==null?null:btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
    function options(o){
        o.challenge=decode(o.challenge);
        if(o.user)o.user.id=decode(o.user.id);
        for(const field of ["allowCredentials","excludeCredentials"])if(o[field])o[field]=o[field].map(x=>({...x,id:decode(x.id)}));
        return o;
    }
    function serialize(c){
        const r=c.response;
        const response={clientDataJSON:encode(r.clientDataJSON)};
        if(r.attestationObject){response.attestationObject=encode(r.attestationObject);response.transports=r.getTransports?r.getTransports():[];}
        else{response.authenticatorData=encode(r.authenticatorData);response.signature=encode(r.signature);response.userHandle=encode(r.userHandle);}
        return JSON.stringify({id:c.id,rawId:encode(c.rawId),type:c.type,response,clientExtensionResults:c.getClientExtensionResults()});
    }
    async function post(url,body){
        const r=await fetch(url,{method:"POST",body,credentials:"same-origin",cache:"no-store"});
        if(!r.ok)throw Error(r.status===429?"Zu viele Versuche. Bitte später erneut versuchen.":"Anfrage fehlgeschlagen. Prüfe Passwort, Einmalcode und die konfigurierte HTTPS-Adresse.");
        return r.json();
    }
    async function run(el,registration){
        const status=registration?el.querySelector("[data-passkey-status]"):el.parentElement.querySelector("[data-passkey-status]");
        const button=registration?el.querySelector("button"):el;
        if(!window.isSecureContext||!window.PublicKeyCredential||!navigator.credentials){status.textContent="Passkeys benötigen HTTPS und einen kompatiblen Browser.";return;}
        button.disabled=true;status.textContent="Passkey-Anfrage wird gestartet …";
        try{
            const start=registration?new FormData(el):new FormData();
            if(!registration)start.set("csrf",el.dataset.csrf);
            const finish=new FormData();finish.set("csrf",start.get("csrf"));
            if(registration)finish.set("label",start.get("label")||"");
            const publicKey=options(await post(el.dataset.start,start));
            start.delete("password");start.delete("code");
            if(registration){el.elements.password.value="";if(el.elements.code)el.elements.code.value="";}
            const credential=registration?await navigator.credentials.create({publicKey}):await navigator.credentials.get({publicKey});
            if(!credential)throw Error("Keine Passkey-Antwort.");
            finish.set("credential",serialize(credential));
            await post(el.dataset.finish,finish);
            window.location.assign(registration?"/account":"/dashboard");
        }catch(e){status.textContent=e.name==="NotAllowedError"?"Passkey-Anfrage abgebrochen oder abgelaufen.":e.message;}
        finally{button.disabled=false;}
    }
    for(const el of document.querySelectorAll("[data-passkey-register]"))el.addEventListener("submit",e=>{e.preventDefault();run(el,true);});
    for(const el of document.querySelectorAll("[data-passkey-login]"))el.addEventListener("click",()=>run(el,false));
})();
