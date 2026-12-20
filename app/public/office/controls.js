export async function render(ui) {
  const {root, t, el, api, actor, lang, view, params, notice, detail, button} = ui;
  const can = id => actor.actions.includes(id);
  const input = (value="", options={}) => el("input", {value,required:true,...options});
  const field = (label, control) => el("label", {}, label, control);
  const select = (options,value) => el("select", {}, Object.entries(options).map(([id,name]) =>
    el("option", {value:id,selected:id===value}, name)));
  const section = (name,...body) => el("section", {}, el("h2", {}, name), ...body);
  const output = el("div", {"aria-live":"polite"});
  const why = () => input("", {maxlength:1500});
  const valid = (...entries) => entries.every(item => item.reportValidity() && item.value.trim());
  const rev = t("Révision","Revision");
  const save = t("Enregistrer la révision","Save revision");
  const reason = t("Motif de la modification","Reason for the change");
  const unavailable = () => root.append(t("Aucune autorisation pour cette action.","No permission for this action."));
  const list = (values) => el("dl",{},Object.entries(values).map(([k,v])=>[el("dt",{},k),el("dd",{},String(v??"—"))]));
  const done = () => notice(t("Révision enregistrée.","Revision saved."));

  function sources(){
    if(!can("S01")) return unavailable();
    const id = input(params.get("id") || "");
    const edition = input(params.get("edition") || "");
    const uses = {read:t("Consulter","Read"),reference:t("Citer","Cite"),store:t("Conserver","Retain"),
      model:t("Transmettre au modèle","Submit to model")};
    const types = {unknown:t("Non identifiée","Unknown"),doubtful:t("Douteuse","Doubtful"),identified:t("Identifiée","Identified")};
    const load = async () => {
      if(!valid(id,edition)) return;
      const key = {id:id.value.trim(),edition:edition.value.trim()};
      const {profile} = await api("S01",key);
      const classification = select(types,profile?.classification || "unknown");
      const note = why();
      const impact = el("div",{});
      const editor = el("div",{});
      const entries = new Map();
      function add(mode,rule={}){
        const use = select(uses,rule.use);
        const scope = {};
        const dates = {};
        const names={domain:t("Domaine","Domain"),kind:t("Type de sujet","Subject kind"),
          subjectId:t("Sujet","Subject"),claimId:t("Affirmation","Assertion")};
        const labels={reviewAt:t("Réexaminer le","Review on"),startsAt:t("Valable à partir du","Valid from"),
          expires:t("Fin de validité","Expires")};
        for(const key of Object.keys(names)) scope[key]=input(rule.scope?.[key],{required:false});
        for(const key of mode==="grants"?Object.keys(labels):["reviewAt"])
          dates[key]=input(rule[key],{required:false,placeholder:"2027-01-01T00:00:00Z"});
        const row = el("fieldset",{},el("legend",{},mode==="grants"?t("Autorisation","Grant"):t("Restriction","Restriction")),
          field(t("Usage","Use"),use),
          el("details",{},el("summary",{},t("Périmètre et dates UTC","Scope and UTC dates")),
            el("div",{class:"grid"},Object.entries(scope).map(([k,v])=>field(names[k],v)),
              Object.entries(dates).map(([k,v])=>field(labels[k],v)))),
          button(t("Supprimer cette règle","Remove rule"),()=>{entries.delete(row);row.remove();},true));
        const values = fields=>Object.fromEntries(Object.entries(fields).filter(([,v])=>v.value.trim())
          .map(([k,v])=>[k,v.value.trim()]));
        entries.set(row, data=>data[mode].push({use:use.value,scope:values(scope),...values(dates)}));
        editor.append(row);
      }
      for(const mode of ["grants","restrictions"]) for(const rule of profile?.[mode]||[]) add(mode,rule);
      output.replaceChildren(section(key.id+" · "+key.edition,
        profile?list({[rev]:profile.revision,[t("Identification","Identity")]:types[profile.classification],
          [reason]:profile.reason}):el("p",{},t("Aucune règle explicite pour cette édition.","No explicit profile for this edition.")),
        can("S03") && button(t("Examiner les conséquences","Check impact"), async()=>{
          const data=await api("S03",key);
          impact.replaceChildren(...Object.entries(data).filter(([,v])=>Array.isArray(v))
            .map(([k,v])=>detail(v,k+" ("+v.length+")")));
        },true),impact,profile&&detail(profile)));
      if(!can("S02")||actor.kind!=="human")return;
      output.append(section(t("Usages autorisés","Permitted uses"),
        el("p",{},t("Seuls les usages autorisés restent possibles. Une restriction prime sur une autorisation.",
          "Only granted uses are allowed. A restriction takes precedence over a grant.")),
        field(t("Identification","Identity"),classification),editor,
        el("div",{class:"actions"},button(t("Ajouter une autorisation","Add grant"),()=>add("grants"),true),
          button(t("Ajouter une restriction","Add restriction"),()=>add("restrictions"),true)),
        field(reason,note),button(save,async()=>{
          if(!valid(note))return;
          const rules={grants:[],restrictions:[]};
          for(const read of entries.values()) read(rules);
          await api("S02",{...key,classification:classification.value,reason:note.value.trim(),
            revision:profile?.revision||0,...rules});
          await load();done();
        })));
    };
    for(const node of [id,edition]) node.addEventListener("input",()=>output.replaceChildren());
    root.append(el("div",{class:"grid"},field(t("Nom exact de la source","Exact source name"),id),
      field(t("Édition","Edition"),edition)),button(t("Consulter les règles","Show rules"),load),output);
    if(id.value&&edition.value)return load();
  }

  async function roles(){
    const job = input(params.get("job")||"");
    const reports = el("div",{"aria-live":"polite"});
    if(can("G05")) root.append(section(t("Rapports d’une exécution","Run reports"),
      field(t("Identifiant du travail","Job ID"),job),button(t("Afficher le bilan","Show summary"),async()=>{
        if(!valid(job))return;
        const data = await api("G05",{id:job.value.trim()});
        reports.replaceChildren(list({[rev]:data.jobRevision,[t("Rapports reçus","Reports received")]:data.reports.length,
          [t("Étapes en attente","Pending steps")]:data.pendingReports.length,
          [t("Relevés de quota manquants","Missing quota observations")]:data.missingQuotaObservations}),
          data.reports.map(item=>el("article",{},el("h3",{},item.role," · ",item.step),
            el("p",{},item.outcome," · ",item.rationale),detail(item))),detail(data));
      }),reports));
    if(!can("G01"))return;
    const role = select({author:t("Rédaction","Author"),reviewer:t("Relecture","Reviewer"),
      validator:t("Validation","Validator")},"author");
    const version = input("", {type:"number",required:false,min:0,placeholder:t("Actuelle","Current")});
    const load = async()=>{
      const id = role.value;
      const current = await api("G01",{id,revision:version.value||undefined});
      const s=current.resolved.settings;
      output.replaceChildren(list({[rev]:current.revision,[t("Modèle","Model")]:s.model,
        [t("Guide","Guide")]:current.resolved.guide.id,[t("Règle","Policy")]:s.policy_id}),
        detail(current.resolved,t("Configuration complète","Full configuration")));
      if(version.value || !can("G02") || !can("G03") || ui.domain!=="general")return;
      const controls = {effort:select({low:t("Faible","Low"),medium:t("Moyen","Medium"),high:t("Élevé","High")},s.effort)};
      const labels={dispatch_seconds:t("Durée maximale en secondes","Maximum seconds"),
        max_attempts:t("Maximum de tentatives","Maximum attempts"),token_budget:t("Budget de jetons","Token budget"),
        priority:t("Priorité","Priority")};
      const preview = el("div",{"aria-live":"polite"});
      const note = why();
      const fields=Object.entries(labels).map(([key,label])=>{
        controls[key]=input(s[key]??"",{type:"number",min:key==="priority"?0:1,required:key!=="token_budget"});
        return field(label,controls[key]);
      });
      for(const ctrl of Object.values(controls))ctrl.addEventListener("input",()=>preview.replaceChildren());
      output.append(section(t("Réglages du rôle","Role settings"),el("div",{class:"grid"},
        field(t("Effort de raisonnement","Reasoning effort"),controls.effort),fields),
        button(t("Comparer les réglages","Compare settings"),async()=>{
          const settings={effort:controls.effort.value};
          for(const key of Object.keys(labels)){
            if(!controls[key].reportValidity())return;
            settings[key]=controls[key].value===""?null:Number(controls[key].value);
          }
          const delta=Object.keys(settings).filter(k=>settings[k]!==s[k]);
          if(!delta.length)throw Error(t("Aucun changement.","No changes."));
          const proposal=await api("G02",{id,settings});
          if(proposal.revision!==current.revision)throw Error(t("Actualisez le rôle.","Reload the role."));
          preview.replaceChildren(el("ul",{},delta.map(k=>el("li",{},labels[k]||t("Effort","Effort")," · ",
            String(s[k]??"—")," → ",String(settings[k]??"—")))),detail(proposal),field(reason,note),
            button(save,async()=>{
              if(!valid(note))return;
              await api("G03",{id,settings,revision:proposal.revision,
                comparisonDigest:proposal.comparisonDigest,reason:note.value.trim()});
              await load();done();
            }));
        }),preview));
    };
    for(const ctrl of [role,version])ctrl.addEventListener("input",()=>output.replaceChildren());
    root.prepend(section(t("Configuration","Configuration"),el("div",{class:"grid"},
      field(t("Rôle","Role"),role),field(rev,version)),button(t("Charger","Load"),load),output));
    await load();
  }

  async function workers(){
    const states={queued:t("En attente","Queued"),running:t("En cours","Running"),
      stopped:t("Arrêté","Stopped"),completed:t("Terminé","Completed"),failed:t("Échec","Failed")};
    const state=select({"":t("Tous les états","All states"),...states},"");
    const plan=input(params.get("planId")||"",{required:false});
    const card=row=>{
      const {id,revision,attemptId,usage}=row;
      const box=el("article",{},el("h3",{},states[row.status]+" · ",row.planId),
        list({[t("Travail","Job")]:id,[t("Réservé","Reserved")]:usage.reservedTotal,
          [t("Consommation confirmée","Confirmed use")]:usage.confirmedTotal,
          [t("Dépassement","Overrun")]:usage.overrunTotal,
          [t("Depuis","Since")]:new Date(row.windowStart*1000).toLocaleString(lang)}),
        row.block&&el("p",{class:"error"},row.block),detail(row),
        can("G05")&&ui.link("/admin/roles?job="+encodeURIComponent(id),t("Rapports","Reports")));
      if(can("W03") && ["running","queued"].includes(row.status)){
        const note=why(), host=input(), worker=input();
        const act=async action=>{
          const transfer=action==="transfer";
          if(!valid(note)||transfer&&!valid(worker,host))return;
          await api("W03",{id,revision,attemptId,reason:note.value.trim(),action,
            ...(transfer?{workerId:worker.value,hostId:host.value}:{})});
          await load();done();
        };
        box.append(el("details",{},el("summary",{},t("Arrêt ou transfert","Stop or handoff")),
          field(reason,note),button(t("Libérer la tentative","Release attempt"),()=>act("release")),
          row.status==="queued"&&el("div",{},field(t("Nouveau service","New worker"),worker),
            field(t("Nouvel hôte","New host"),host),button(t("Transférer","Transfer"),()=>act("transfer")))));
      }
      const needsEffect=row.recoveryOptions.includes("reconcile-effects");
      const needsUsage=row.recoveryOptions.includes("reconcile-usage");
      if(can("W04")&&can("A18")&&usage.reservationId&&(needsUsage||needsEffect)){
        const amount=input(usage.confirmed??"",{type:"number",min:0,readonly:!needsUsage}), note=why();
        const choices={none:t("Aucun","None"),applied:t("Appliqué","Applied")};
        const effect=select({unknown:t("Inconnu","Unknown"),...choices},row.effectState);
        effect.disabled=!needsEffect;
        box.append(el("details",{},el("summary",{},needsUsage?t("Rapprocher le relevé","Reconcile usage"):
          t("Vérifier l’effet avant toute reprise","Verify outcome before retrying")),
          field(t("Quantité mesurée","Measured amount"),amount),field(t("Effet vérifié","Verified effect"),effect),
          field(reason,note),button(t("Enregistrer le contrôle","Record check"),async()=>{
            if(!valid(amount,note))return;
            if(!needsUsage&&effect.value==="unknown")throw Error(t("Confirmez l’effet constaté.","Confirm the observed outcome."));
            await api("W04",{id,revision,attemptId,reservationRevision:usage.reservationRevision,
              actual:Number(amount.value),reason:note.value.trim(),...(needsEffect?{effect:effect.value}:{})});
            await load();done();
          })));
      }
      return box;
    };
    async function load(cursor){
      if(!can("W05"))return;
      const filters={status:state.value||undefined,planId:plan.value.trim()||undefined,cursor};
      const data=await api("W05",filters);
      output.replaceChildren(...(data.items.length?data.items.map(card):
        [el("p",{},t("Aucun travail pour ces critères.","No matching jobs."))]),
        ...(data.next?[button(t("Page suivante","Next page"),()=>load(data.next))]:[]));
    }
    if(can("W05"))root.append(el("div",{class:"grid"},field(t("Programme","Plan"),plan),
      field(t("État","State"),state)), button(t("Actualiser","Refresh"),()=>load()),output);
    if(can("W04")){
      const note=why(), receipt=el("div",{});
      const sweep=async cursor=>{
        if(!valid(note))return;
        const result=await api("W04",{reason:note.value.trim(),limit:30,cursor});
        receipt.replaceChildren(detail(result),...(result.next!=null?
          [button(t("Continuer","Continue"),()=>sweep(result.next))]:[]));
        await load();
      };
      root.append(section(t("Reprise des travaux interrompus","Recover interrupted jobs"),
        el("p",{},t("Arrête les tentatives expirées et signale les usages à rapprocher. Aucun lancement automatique.",
          "Stops expired attempts and flags unresolved usage. No automatic dispatch.")),
        field(reason,note),button(t("Traiter les expirations","Process expirations"),()=>sweep()),receipt));
    }
    return load();
  }

  if(view.path==="/admin/workers")return workers();
  if(view.path==="/admin/roles")return roles();
  if(view.path==="/admin/sources")return sources();
  unavailable();
}
