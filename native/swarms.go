package main

// What a `swarm` declaration must say, as the swarm loop in
// kosika/checker.py has it: at least one agent, each named once and all of
// them declared, a workflow that exists and that actually uses them, a human
// approval gate, and a round count between 1 and 32.

import (
	"sort"
	"strings"
)

// workflowAgents are the agents a workflow uses, following the workflows it
// calls, as workflow_agents in kosika/checker.py does.
func (c *checker) workflowAgents(name string, seen map[string]bool) map[string]bool {
	found := map[string]bool{}
	if seen[name] || c.workflows[name] == nil {
		return found
	}
	seen[name] = true
	for _, step := range c.workflows[name].Steps {
		call := step.Call
		if call == nil {
			continue
		}
		switch call.Kind {
		case "tool", "agent":
			// A tool call is made through an agent; an agent call names one.
			agent := call.Agent
			if call.Kind == "agent" {
				agent = call.Name
			}
			found[agent] = true
		case "workflow":
			for agent := range c.workflowAgents(call.Name, seen) {
				found[agent] = true
			}
		}
	}
	return found
}

func sortedNames(names map[string]bool) []string {
	ordered := make([]string, 0, len(names))
	for name := range names {
		ordered = append(ordered, name)
	}
	sort.Strings(ordered)
	return ordered
}

func (c *checker) checkSwarms() {
	for _, swarm := range c.program.Swarms {
		if len(swarm.Agents) == 0 {
			checkFail("Swarm %s requires at least one agent", pyRepr(swarm.Name))
		}
		listed := map[string]bool{}
		duplicate := ""
		for _, agent := range swarm.Agents {
			if listed[agent] {
				duplicate = agent
				break
			}
			listed[agent] = true
		}
		if duplicate != "" {
			checkFail("Swarm %s lists a duplicate agent", pyRepr(swarm.Name))
		}
		unknown := map[string]bool{}
		for _, agent := range swarm.Agents {
			if c.agents[agent] == nil {
				unknown[agent] = true
			}
		}
		if len(unknown) > 0 {
			checkFail("Swarm %s names unknown agent(s): %s", pyRepr(swarm.Name), strings.Join(sortedNames(unknown), ", "))
		}
		if c.workflows[swarm.Workflow] == nil {
			checkFail("Swarm %s names unknown workflow %s", pyRepr(swarm.Name), pyRepr(swarm.Workflow))
		}
		if !swarm.Approval {
			checkFail("Swarm %s must require human approval", pyRepr(swarm.Name))
		}
		if swarm.MaxRounds < 1 || swarm.MaxRounds > 32 {
			checkFail("Swarm max_rounds must be an integer from 1 to 32")
		}
		used := c.workflowAgents(swarm.Workflow, map[string]bool{})
		unused := map[string]bool{}
		for _, agent := range swarm.Agents {
			if !used[agent] {
				unused[agent] = true
			}
		}
		if len(unused) > 0 {
			checkFail("Swarm %s lists agent(s) that %s never uses: %s", pyRepr(swarm.Name), pyRepr(swarm.Workflow), strings.Join(sortedNames(unused), ", "))
		}
	}
}
