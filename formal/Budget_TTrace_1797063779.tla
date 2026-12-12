---- MODULE Budget_TTrace_1797063779 ----
EXTENDS Sequences, TLCExt, Toolbox, Naturals, TLC, Budget, Budget_TEConstants

_expression ==
    LET Budget_TEExpression == INSTANCE Budget_TEExpression
    IN Budget_TEExpression!expression
----

_trace ==
    LET Budget_TETrace == INSTANCE Budget_TETrace
    IN Budget_TETrace!trace
----

_inv ==
    ~(
        TLCGet("level") = Len(_TETrace)
        /\
        phase = ((j1 :> "running" @@ j2 :> "running"))
        /\
        truespend = (18)
        /\
        spent = ((j1 :> 12 @@ j2 :> 6))
        /\
        persisted = (0)
        /\
        runs = ((j1 :> 1 @@ j2 :> 1))
        /\
        seen = ((j1 :> 0 @@ j2 :> 0))
    )
----

_init ==
    /\ persisted = _TETrace[1].persisted
    /\ seen = _TETrace[1].seen
    /\ runs = _TETrace[1].runs
    /\ spent = _TETrace[1].spent
    /\ phase = _TETrace[1].phase
    /\ truespend = _TETrace[1].truespend
----

_next ==
    /\ \E i,j \in DOMAIN _TETrace:
        /\ \/ /\ j = i + 1
              /\ i = TLCGet("level")
        /\ persisted  = _TETrace[i].persisted
        /\ persisted' = _TETrace[j].persisted
        /\ seen  = _TETrace[i].seen
        /\ seen' = _TETrace[j].seen
        /\ runs  = _TETrace[i].runs
        /\ runs' = _TETrace[j].runs
        /\ spent  = _TETrace[i].spent
        /\ spent' = _TETrace[j].spent
        /\ phase  = _TETrace[i].phase
        /\ phase' = _TETrace[j].phase
        /\ truespend  = _TETrace[i].truespend
        /\ truespend' = _TETrace[j].truespend

\* Uncomment the ASSUME below to write the states of the error trace
\* to the given file in Json format. Note that you can pass any tuple
\* to `JsonSerialize`. For example, a sub-sequence of _TETrace.
    \* ASSUME
    \*     LET J == INSTANCE Json
    \*         IN J!JsonSerialize("Budget_TTrace_1797063779.json", _TETrace)

=============================================================================

 Note that you can extract this module `Budget_TEExpression`
  to a dedicated file to reuse `expression` (the module in the 
  dedicated `Budget_TEExpression.tla` file takes precedence 
  over the module `Budget_TEExpression` below).

---- MODULE Budget_TEExpression ----
EXTENDS Sequences, TLCExt, Toolbox, Naturals, TLC, Budget, Budget_TEConstants

expression == 
    [
        \* To hide variables of the `Budget` spec from the error trace,
        \* remove the variables below.  The trace will be written in the order
        \* of the fields of this record.
        persisted |-> persisted
        ,seen |-> seen
        ,runs |-> runs
        ,spent |-> spent
        ,phase |-> phase
        ,truespend |-> truespend
        
        \* Put additional constant-, state-, and action-level expressions here:
        \* ,_stateNumber |-> _TEPosition
        \* ,_persistedUnchanged |-> persisted = persisted'
        
        \* Format the `persisted` variable as Json value.
        \* ,_persistedJson |->
        \*     LET J == INSTANCE Json
        \*     IN J!ToJson(persisted)
        
        \* Lastly, you may build expressions over arbitrary sets of states by
        \* leveraging the _TETrace operator.  For example, this is how to
        \* count the number of times a spec variable changed up to the current
        \* state in the trace.
        \* ,_persistedModCount |->
        \*     LET F[s \in DOMAIN _TETrace] ==
        \*         IF s = 1 THEN 0
        \*         ELSE IF _TETrace[s].persisted # _TETrace[s-1].persisted
        \*             THEN 1 + F[s-1] ELSE F[s-1]
        \*     IN F[_TEPosition - 1]
    ]

=============================================================================



Parsing and semantic processing can take forever if the trace below is long.
 In this case, it is advised to uncomment the module below to deserialize the
 trace from a generated binary file.

\*
\*---- MODULE Budget_TETrace ----
\*EXTENDS IOUtils, TLC, Budget, Budget_TEConstants
\*
\*trace == IODeserialize("Budget_TTrace_1797063779.bin", TRUE)
\*
\*=============================================================================
\*

---- MODULE Budget_TETrace ----
EXTENDS TLC, Budget, Budget_TEConstants

trace == 
    <<
    ([phase |-> (j1 :> "idle" @@ j2 :> "idle"),truespend |-> 0,spent |-> (j1 :> 0 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 0 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "idle"),truespend |-> 0,spent |-> (j1 :> 0 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "idle"),truespend |-> 0,spent |-> (j1 :> 0 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "idle"),truespend |-> 3,spent |-> (j1 :> 3 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "idle"),truespend |-> 3,spent |-> (j1 :> 3 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "idle"),truespend |-> 6,spent |-> (j1 :> 6 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "idle"),truespend |-> 6,spent |-> (j1 :> 6 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "idle"),truespend |-> 9,spent |-> (j1 :> 9 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "idle"),truespend |-> 9,spent |-> (j1 :> 9 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 0),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "running"),truespend |-> 9,spent |-> (j1 :> 9 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "checked"),truespend |-> 9,spent |-> (j1 :> 9 @@ j2 :> 0),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "running"),truespend |-> 12,spent |-> (j1 :> 9 @@ j2 :> 3),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "checked" @@ j2 :> "checked"),truespend |-> 12,spent |-> (j1 :> 9 @@ j2 :> 3),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "checked"),truespend |-> 15,spent |-> (j1 :> 12 @@ j2 :> 3),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)]),
    ([phase |-> (j1 :> "running" @@ j2 :> "running"),truespend |-> 18,spent |-> (j1 :> 12 @@ j2 :> 6),persisted |-> 0,runs |-> (j1 :> 1 @@ j2 :> 1),seen |-> (j1 :> 0 @@ j2 :> 0)])
    >>
----


=============================================================================

---- MODULE Budget_TEConstants ----
EXTENDS Budget

CONSTANTS j1, j2

=============================================================================

---- CONFIG Budget_TTrace_1797063779 ----
CONSTANTS
    Jobs = { j1 , j2 }
    Limit = 10
    Est = 1
    Costs = { 1 , 3 }
    MaxRuns = 4
    Mode = "old"
    j1 = j1
    j2 = j2

INVARIANT
    _inv

CHECK_DEADLOCK
    \* CHECK_DEADLOCK off because of PROPERTY or INVARIANT above.
    FALSE

INIT
    _init

NEXT
    _next

CONSTANT
    _TETrace <- _trace

ALIAS
    _expression
=============================================================================
\* Generated on Sat Dec 12 08:23:00 UTC 2026